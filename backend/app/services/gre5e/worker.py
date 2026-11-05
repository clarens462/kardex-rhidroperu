"""Local HTTPS rehearsal using the existing outbox coordinator. No official worker activation.

The sealed PostgreSQL schema is offline-only. Official persistence needs a reviewed
successor; this entry point exits before reading secrets, opening a DB or networking.
"""
from .client import ConsultaOffline5E, ErrorRestOffline
from .contracts import ErrorConector, Estado
from .packet import integridad
from .service import ConectorOffline
from .sunat_real import ClienteSunatGre, ErrorSunat, HOSTS, TransporteHttpsSunat
from dataclasses import replace
from sqlalchemy import text


class ClienteEnsayoHttps:
    """Adapt the implemented HTTP client to the existing offline coordinator, loopback only."""
    modo = 'OFFLINE'

    def __init__(self, cliente, identidad, *, configuracion_oficial=None):
        if type(cliente) is not ClienteSunatGre or type(cliente._t) is not TransporteHttpsSunat:
            raise ErrorConector('CLIENTE_ENSAYO_INVALIDO')
        if configuracion_oficial is None:
            if not cliente._t.simulado or set(cliente._t._destinos) != HOSTS:
                raise ErrorConector('ENSAYO_REQUIERE_TODOS_LOS_DESTINOS_LOCALES')
        else:
            from .sunat_real import ConfiguracionConexionOficial
            if (type(configuracion_oficial) is not ConfiguracionConexionOficial or cliente._t.simulado
                or cliente._t._oficial is not configuracion_oficial
                or (configuracion_oficial.tenant_id,configuracion_oficial.empresa_id)!=(identidad.tenant_id,identidad.empresa_id)
                or configuracion_oficial.habilitacion!=cliente._h):
                raise ErrorConector('CONFIGURACION_OFICIAL_DISCORDANTE')
        if cliente._h.ruc != identidad.ruc:
            raise ErrorConector('HABILITACION_DE_OTRO_RUC')
        self._cliente = cliente
        self._identidad = identidad
        self.simulado = cliente._t.simulado

    def _exigir(self, identidad):
        if identidad != self._identidad:
            raise ErrorConector('ENSAYO_FUERA_DE_AMBITO')

    def autenticar(self, identidad):
        self._exigir(identidad)
        return self._cliente.token()

    def enviar(self, identidad, row):
        self._exigir(identidad)
        integridad(identidad, bytes(row['xml']), bytes(row['zip']), row['hash_xml'], row['hash_zip'])
        try:
            return self._cliente.enviar(identidad.nombre, bytes(row['xml']))
        except ErrorSunat as error:
            raise ErrorRestOffline(error.status, error.codigos) from None

    def consultar(self, identidad, ticket):
        self._exigir(identidad)
        try:
            result = self._cliente.consultar(ticket)
        except ErrorSunat as error:
            raise ErrorRestOffline(error.status, error.codigos) from None
        return ConsultaOffline5E(result.codigo, result.cdr_zip, result.codigos)


class WorkerEnsayo:
    """One explicit scoped item per step; leases, audit and recovery stay in the existing repository."""
    def __init__(self, repositorio, cliente, autorizador, identidad, *, politica_cdr=None, configuracion_oficial=None):
        self.identidad = identidad
        self.configuracion_oficial = configuracion_oficial
        self.conector = ConectorOffline(repositorio, ClienteEnsayoHttps(cliente, identidad, configuracion_oficial=configuracion_oficial), autorizador, politica_cdr=politica_cdr)

    def candidatos(self, *, limite=25, max_intentos=12, espera_segundos=5):
        """Read the existing queue under the existing dedicated-login/RLS checks.

        Claiming stays in OutboxTrabajadorPostgres: listing never grants a lease.
        Unknown POSTs without a ticket and received untrusted CDRs require reconciliation.
        """
        if type(limite) is not int or not 1 <= limite <= 100 or type(max_intentos) is not int or not 1 <= max_intentos <= 100:
            raise ErrorConector('LIMITES_WORKER_INVALIDOS')
        if type(espera_segundos) not in (int,float) or not 0 <= espera_segundos <= 300:
            raise ErrorConector('ESPERA_WORKER_INVALIDA')
        repo=self.conector.repo
        i=self.identidad
        with repo._read(i) as connection:
            rows=connection.execute(text('''SELECT id,guia_id,actor_id,serie,correlativo,lease_id
                FROM public.gre_outbox_5e
                WHERE tenant_id=:tenant AND empresa_id=:empresa AND ruc=:ruc
                  AND intentos<:max_intentos
                  AND NOT (COALESCE(issue,'')='AUTH_PREENVIO_FALLIDA'
                      AND COALESCE(recibo->>'http_status','') IN ('400','401','403','415'))
                  AND (COALESCE(issue,'')<>'AUTH_PREENVIO_FALLIDA' OR
                      (SELECT count(*) FROM public.gre_outbox_eventos_5e e
                       WHERE e.envio_id=gre_outbox_5e.id AND e.tenant_id=:tenant AND e.empresa_id=:empresa
                         AND e.payload->>'tipo'='AUTH_FALLIDA_SIN_ENVIO')<:max_intentos)
                  AND ((lease_id IS NOT NULL AND lease_hasta<=clock_timestamp())
                    OR (lease_id IS NULL AND cdr IS NULL
                      AND (estado='PENDIENTE_ENVIO' OR (ticket IS NOT NULL AND estado IN
                        ('ENVIADA_CON_TICKET','EN_PROCESAMIENTO','RESULTADO_DESCONOCIDO','ERROR_TRANSPORTE')))
                      AND actualizado_en<=clock_timestamp()-(LEAST(300,:espera * power(2,LEAST(intentos,6))) * interval '1 second')))
                ORDER BY actualizado_en,id LIMIT :limite'''),dict(tenant=i.tenant_id,empresa=i.empresa_id,ruc=i.ruc,
                    max_intentos=max_intentos,espera=espera_segundos,limite=limite)).mappings().all()
        return [dict(envio=str(row['id']),identidad=replace(i,guia_id=row['guia_id'],actor_id=row['actor_id'],
                    serie=row['serie'],correlativo=row['correlativo']),recuperar=row['lease_id'] is not None) for row in rows]

    def estado_operativo(self, *, max_intentos=12):
        if type(max_intentos) is not int or not 1<=max_intentos<=100:raise ErrorConector('LIMITES_WORKER_INVALIDOS')
        i=self.identidad
        with self.conector.repo._read(i) as connection:
            row=connection.execute(text('''SELECT count(*) AS total,
                count(*) FILTER (WHERE estado='PENDIENTE_ENVIO') AS pendientes,
                count(*) FILTER (WHERE ticket IS NOT NULL) AS con_ticket,
                count(*) FILTER (WHERE estado='RESULTADO_DESCONOCIDO' AND ticket IS NULL) AS conciliacion_sin_ticket,
                count(*) FILTER (WHERE cdr IS NOT NULL AND NOT cdr_confiable) AS cdr_no_confiable,
                count(*) FILTER (WHERE intentos>=:maximo) AS limite_intentos,
                count(*) FILTER (WHERE issue='AUTH_PREENVIO_FALLIDA' AND recibo->>'http_status' IN ('400','401','403','415')) AS credenciales_bloqueadas
                FROM public.gre_outbox_5e WHERE tenant_id=:tenant AND empresa_id=:empresa AND ruc=:ruc'''),
                dict(tenant=i.tenant_id,empresa=i.empresa_id,ruc=i.ruc,maximo=max_intentos)).mappings().one()
        return {key:int(value) for key,value in row.items()}

    def ciclo(self, *, limite=25, max_intentos=12, espera_segundos=5):
        """Bounded, observable local work; no secrets or remote error text in the result."""
        summary=dict(candidatos=0,procesados=0,recuperados=0,fallidos=0,requieren_revision=0)
        for candidate in self.candidatos(limite=limite,max_intentos=max_intentos,espera_segundos=espera_segundos):
            summary['candidatos']+=1
            i=candidate['identidad']
            try:
                # Candidate is supplied by the scoped DB read, never by HTTP or untrusted config.
                worker=WorkerEnsayo(self.conector.repo,self.conector.cliente._cliente,self.conector.autorizador,i,
                    politica_cdr=self.conector.politica_cdr,configuracion_oficial=self.configuracion_oficial)
                if candidate['recuperar']:
                    worker.conector.recuperar(i,candidate['envio'])
                    summary['recuperados']+=1
                result=worker.procesar(candidate['envio'])
                summary['procesados']+=1
                if result['estado']==Estado.RESULTADO_DESCONOCIDO:summary['requieren_revision']+=1
            except ErrorConector:
                summary['fallidos']+=1
        return summary

    def ejecutar(self, stop, *, intervalo=5, observar=None):
        """Cooperative shutdown: finish at most the current bounded cycle, then stop.

        The client is loopback-only and the DB identity is rechecked on each transaction.
        Caller owns the dedicated engine; CLI production activation remains disabled.
        """
        if type(intervalo) not in (int,float) or not 1<=intervalo<=30:
            raise ErrorConector('INTERVALO_WORKER_INVALIDO')
        while not stop.is_set():
            summary=self.ciclo(espera_segundos=intervalo)
            if observar is not None:observar(summary)
            stop.wait(intervalo)

    def procesar(self, envio_id):
        row = self.conector.obtener(self.identidad, envio_id)
        if row['estado'] == Estado.PENDIENTE_ENVIO:
            return self.conector.enviar(self.identidad, envio_id)
        if row.get('ticket') and row['estado'] in (
            Estado.ENVIADA_CON_TICKET, Estado.EN_PROCESAMIENTO,
            Estado.RESULTADO_DESCONOCIDO, Estado.ERROR_TRANSPORTE,
        ):
            return self.conector.consultar(self.identidad, envio_id)
        return row  # Uncertain send without ticket always needs reconciliation; never requeue it.


def main():
    print('GRE_WORKER_DESACTIVADO: falta sucesor de persistencia oficial y autorización de emisión')
    return 78


if __name__ == '__main__':
    raise SystemExit(main())
