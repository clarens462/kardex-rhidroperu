import {
  IconConstruccion,
} from "../ui/iconBank";


interface ModulePlaceholderProps {
  title: string;
  description: string;
  phase?: string;
}


export function ModulePlaceholder({
  title,
  description,
  phase = "Fase 16",
}: ModulePlaceholderProps) {
  return (
    <div className="page-stack">
      <section className="page-heading">
        <div>
          <span className="eyebrow">
            {phase}
          </span>

          <h1>
            {title}
          </h1>

          <p>
            {description}
          </p>
        </div>
      </section>

      <section className="placeholder-card">
        <div className="placeholder-icon">
          <IconConstruccion
            size={28}
          />
        </div>

        <div>
          <h2>
            Módulo preparado
          </h2>

          <p>
            La navegación y los
            permisos ya están
            conectados. La pantalla
            operativa se implementará
            en el siguiente bloque.
          </p>
        </div>
      </section>
    </div>
  );
}
