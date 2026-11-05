"""Immutable authorized file response, retaining Starlette HTTP range semantics."""
from hashlib import sha256
import os
import stat
from secrets import token_hex

from fastapi import HTTPException
from starlette.datastructures import MutableHeaders
from starlette.responses import FileResponse


class VerifiedFileResponse(FileResponse):
    """Snapshot bounded bytes before HTTP headers; never reopen a physical path.

    Ownership/capability/project authorization belongs to the caller. Expected
    hash/size come from that authorized DB record, never a client parameter.
    FileResponse supplies headers, range parsing, If-Range and multipart format.
    """
    def __init__(self, path, *, expected_sha256: str, expected_size: int, **kwargs):
        if not isinstance(expected_size, int) or not 0 < expected_size <= 20 * 1024 * 1024:
            raise HTTPException(status_code=500, detail='El archivo almacenado no es valido.')
        try:
            with open(path, 'rb') as stream:
                info = os.fstat(stream.fileno())
                if not stat.S_ISREG(info.st_mode) or info.st_size != expected_size:
                    raise ValueError('SIZE_MISMATCH')
                content = stream.read(expected_size + 1)
            if len(content) != expected_size or sha256(content).hexdigest() != expected_sha256.lower():
                raise ValueError('CONTENT_MISMATCH')
        except (OSError, ValueError, AttributeError):
            raise HTTPException(status_code=500, detail='El archivo almacenado no es valido.') from None
        self._verified_content = content
        super().__init__(path, stat_result=info, **kwargs)

    async def _send_content(self, send, content, *, more_body=False):
        for start in range(0, len(content), self.chunk_size):
            end = start + self.chunk_size
            await send({'type': 'http.response.body', 'body': content[start:end],
                        'more_body': more_body or end < len(content)})
        if not content:
            await send({'type': 'http.response.body', 'body': b'', 'more_body': more_body})

    async def _handle_simple(self, send, send_header_only, send_pathsend):
        await send({'type': 'http.response.start', 'status': self.status_code, 'headers': self.raw_headers})
        await self._send_content(send, b'' if send_header_only else self._verified_content)

    async def _handle_single_range(self, send, start, end, file_size, send_header_only):
        headers = MutableHeaders(raw=list(self.raw_headers))
        headers['content-range'] = f'bytes {start}-{end - 1}/{file_size}'
        headers['content-length'] = str(end - start)
        await send({'type': 'http.response.start', 'status': 206, 'headers': headers.raw})
        await self._send_content(send, b'' if send_header_only else self._verified_content[start:end])

    async def _handle_multiple_ranges(self, send, ranges, file_size, send_header_only):
        boundary = token_hex(13)
        length, header = self.generate_multipart(ranges, boundary, file_size, self.headers['content-type'])
        headers = MutableHeaders(raw=list(self.raw_headers))
        headers['content-type'] = f'multipart/byteranges; boundary={boundary}'
        headers['content-length'] = str(length)
        await send({'type': 'http.response.start', 'status': 206, 'headers': headers.raw})
        if send_header_only:
            await self._send_content(send, b'')
            return
        for start, end in ranges:
            await self._send_content(send, header(start, end), more_body=True)
            await self._send_content(send, self._verified_content[start:end], more_body=True)
            await self._send_content(send, b'\r\n', more_body=True)
        await self._send_content(send, f'--{boundary}--'.encode('latin-1'))
