import {
  IconAdjunto,
  IconDocumentos,
  IconExternalLink,
  IconSubir,
} from "../ui/iconBank";
import {
  useCallback,
  useEffect,
  useState,
} from "react";

import {
  abrirDocumentoCompra,
  listarDocumentosCompra,
  subirDocumentoCompra,
} from "../api/documentosCompra";

import type {
  DocumentoCompraItem,
} from "../types/documentoCompra";

import "./CompraDocumentosPanel.css";


interface CompraDocumentoReferencia {
  movimiento_id: number;
  estado_documental: string;
  tipo_documento: string | null;
  numero_documento: string | null;
}


interface Props {
  compra: CompraDocumentoReferencia;
  onCambio?: () => void | Promise<void>;
}


function mensajeError(
  error: unknown,
): string {
  if (
    typeof error === "object" &&
    error !== null &&
    "response" in error
  ) {
    const response = (
      error as {
        response?: {
          data?: {
            detail?: unknown;
          };
        };
      }
    ).response;

    if (
      typeof response?.data?.detail ===
      "string"
    ) {
      return response.data.detail;
    }
  }

  return (
    "No se pudo procesar " +
    "el documento."
  );
}


function tamanoArchivo(
  bytes: number,
): string {
  if (bytes < 1024) {
    return `${bytes} B`;
  }

  if (bytes < 1024 * 1024) {
    return `${(
      bytes / 1024
    ).toFixed(1)} KB`;
  }

  return `${(
    bytes / (1024 * 1024)
  ).toFixed(1)} MB`;
}


export function CompraDocumentosPanel({
  compra,
  onCambio,
}: Props) {
  const [
    tipoDocumento,
    setTipoDocumento,
  ] = useState(
    compra.tipo_documento ||
      "FACTURA",
  );

  const [
    numeroDocumento,
    setNumeroDocumento,
  ] = useState(
    compra.numero_documento ||
      "",
  );

  const [
    observacion,
    setObservacion,
  ] = useState("");

  const [
    archivo,
    setArchivo,
  ] = useState<File | null>(null);

  const [
    documentos,
    setDocumentos,
  ] = useState<
    DocumentoCompraItem[]
  >([]);

  const [
    estadoDocumental,
    setEstadoDocumental,
  ] = useState(
    compra.estado_documental,
  );

  const [
    cargando,
    setCargando,
  ] = useState(false);

  const [
    subiendo,
    setSubiendo,
  ] = useState(false);

  const [
    error,
    setError,
  ] = useState<string | null>(null);

  const [
    mensaje,
    setMensaje,
  ] = useState<string | null>(null);


  const cargarDocumentos =
    useCallback(
      async () => {
        setCargando(true);

        try {
          const resultado =
            await listarDocumentosCompra(
              compra.movimiento_id,
            );

          setDocumentos(
            resultado.documentos,
          );

          setEstadoDocumental(
            resultado.estado_documental,
          );
        } catch (e) {
          setError(
            mensajeError(e),
          );
        } finally {
          setCargando(false);
        }
      },
      [compra.movimiento_id],
    );


  useEffect(() => {
    void cargarDocumentos();
  }, [cargarDocumentos]);


  const subir = async () => {
    setError(null);
    setMensaje(null);

    if (!tipoDocumento.trim()) {
      setError(
        "Selecciona el tipo de documento.",
      );

      return;
    }

    if (
      !compra.numero_documento &&
      !numeroDocumento.trim()
    ) {
      setError(
        "Ingresa el número del comprobante.",
      );

      return;
    }

    if (!archivo) {
      setError(
        "Selecciona el archivo a adjuntar.",
      );

      return;
    }

    setSubiendo(true);

    try {
      const resultado =
        await subirDocumentoCompra({
          movimiento_id:
            compra.movimiento_id,
          tipo_documento:
            tipoDocumento,
          numero_documento:
            numeroDocumento.trim() ||
            compra.numero_documento ||
            null,
          observacion:
            observacion.trim() ||
            null,
          archivo,
        });

      setEstadoDocumental(
        resultado.estado_documental,
      );

      setMensaje(
        "Documento adjuntado correctamente.",
      );

      setArchivo(null);
      setObservacion("");

      const input =
        document.getElementById(
          "archivo-compra",
        ) as HTMLInputElement | null;

      if (input) {
        input.value = "";
      }

      await cargarDocumentos();

      if (onCambio) {
        await onCambio();
      }
    } catch (e) {
      setError(
        mensajeError(e),
      );
    } finally {
      setSubiendo(false);
    }
  };


  return (
    <section className="compra-doc-panel">
      <div className="compra-doc-title">
        <IconAdjunto size={19} />

        <div>
          <h3>
            Documentación de la compra
          </h3>

          <p>
            Movimiento #
            {compra.movimiento_id}
            {" · "}
            Estado:{" "}
            <strong>
              {estadoDocumental}
            </strong>
          </p>
        </div>
      </div>

      <div className="compra-doc-form">
        <label>
          <span>
            Tipo de documento *
          </span>

          <select
            value={tipoDocumento}
            onChange={(event) =>
              setTipoDocumento(
                event.target.value,
              )
            }
          >
            <option value="FACTURA">
              Factura
            </option>

            <option value="BOLETA">
              Boleta
            </option>

            <option value="GUIA_REMISION">
              {"Guía de remisión"}
            </option>

            <option value="ORDEN_COMPRA">
              Orden de compra
            </option>

            <option value="COTIZACION">
              {"Cotización"}
            </option>

            <option value="NOTA_CREDITO">
              {"Nota de crédito"}
            </option>

            <option value="NOTA_DEBITO">
              {"Nota de débito"}
            </option>

            <option value="COMPROBANTE_PAGO">
              Comprobante de pago
            </option>

            <option value="OTRO">
              Otro
            </option>
          </select>
        </label>

        <label>
          <span>
            Número del comprobante *
          </span>

          <input
            type="text"
            value={numeroDocumento}
            onChange={(event) =>
              setNumeroDocumento(
                event.target.value,
              )
            }
            disabled={
              Boolean(
                compra.numero_documento,
              )
            }
            placeholder="Ej. F001-000123"
          />
        </label>

        <label className="compra-doc-file">
          <span>
            Archivo *
          </span>

          <input
            id="archivo-compra"
            type="file"
            accept=".pdf,.jpg,.jpeg,.png,application/pdf,image/jpeg,image/png"
            onChange={(event) =>
              setArchivo(
                event.target.files?.[0] ||
                  null,
              )
            }
          />
        </label>

        <label className="compra-doc-full">
          <span>
            Observación
          </span>

          <input
            type="text"
            value={observacion}
            onChange={(event) =>
              setObservacion(
                event.target.value,
              )
            }
            placeholder="Opcional"
          />
        </label>
      </div>

      {archivo && (
        <div className="compra-doc-selected">
          <IconDocumentos size={17} />

          <span>
            {archivo.name}
          </span>

          <small>
            {tamanoArchivo(
              archivo.size,
            )}
          </small>
        </div>
      )}

      {error && (
        <div className="compra-doc-error">
          {error}
        </div>
      )}

      {mensaje && (
        <div className="compra-doc-success">
          {mensaje}
        </div>
      )}

      <div className="compra-doc-actions">
        <button
          type="button"
          onClick={() =>
            void subir()
          }
          disabled={subiendo}
        >
          <IconSubir size={17} />

          {subiendo
            ? "Subiendo..."
            : "Adjuntar documento"}
        </button>
      </div>

      <div className="compra-doc-list">
        <h4>
          Documentos adjuntos
        </h4>

        {cargando ? (
          <p>Cargando documentos...</p>
        ) : documentos.length === 0 ? (
          <p>
            Todavía no hay documentos
            adjuntos.
          </p>
        ) : (
          documentos.map(
            (documento) => (
              <div
                className="compra-doc-item"
                key={documento.id}
              >
                <IconDocumentos size={18} />

                <div>
                  <strong>
                    {
                      documento
                        .nombre_original
                    }
                  </strong>

                  <span>
                    {
                      documento
                        .tipo_documento
                    }
                    {" · "}
                    versión{" "}
                    {documento.version}
                    {" · "}
                    {tamanoArchivo(
                      documento
                        .tamano_bytes,
                    )}
                  </span>
                </div>

                <button
                  type="button"
                  title="Abrir documento"
                  onClick={() =>
                    void abrirDocumentoCompra(
                      documento.id,
                    )
                  }
                >
                  <IconExternalLink
                    size={17}
                  />
                  Abrir
                </button>
              </div>
            ),
          )
        )}
      </div>
    </section>
  );
}
