import {
  useState,
} from "react";

import type {
  ReactNode,
} from "react";

import {
  IconAgregar,
  IconCerrar,
} from "../../ui/iconBank";


interface FormSectionProps {
  title: string;
  description?: string;
  icon?: ReactNode;
  children: ReactNode;
  className?: string;
}


export function ErpFormSection({
  title,
  description,
  icon,
  children,
  className = "",
}: FormSectionProps) {
  return (
    <section
      className={
        "erp-form-section " +
        className
      }
    >
      <header className="erp-form-section-header">
        {icon && (
          <div className="erp-form-section-icon">
            {icon}
          </div>
        )}

        <div>
          <h2>{title}</h2>

          {description && (
            <p>{description}</p>
          )}
        </div>
      </header>

      <div className="erp-form-section-body">
        {children}
      </div>
    </section>
  );
}


interface FormSubsectionProps {
  title: string;
  description?: string;
  children: ReactNode;
}


export function ErpFormSubsection({
  title,
  description,
  children,
}: FormSubsectionProps) {
  return (
    <div className="erp-form-subsection">
      <div className="erp-form-subsection-title">
        <span>{title}</span>

        {description && (
          <small>{description}</small>
        )}
      </div>

      {children}
    </div>
  );
}


interface FieldProps {
  label: string;
  required?: boolean;
  hint?: string;
  children: ReactNode;
  className?: string;
}


export function ErpField({
  label,
  required = false,
  hint,
  children,
  className = "",
}: FieldProps) {
  return (
    <label
      className={
        "erp-field " +
        className
      }
    >
      <span className="erp-field-label">
        {label}

        {required && (
          <span
            className="erp-field-required"
            aria-hidden="true"
          >
            *
          </span>
        )}
      </span>

      {children}

      {hint && (
        <small className="erp-field-hint">
          {hint}
        </small>
      )}
    </label>
  );
}


interface OptionalFieldProps {
  label: string;
  children: ReactNode;
  initiallyOpen?: boolean;
}


export function ErpOptionalField({
  label,
  children,
  initiallyOpen = false,
}: OptionalFieldProps) {
  const [
    abierto,
    setAbierto,
  ] = useState(initiallyOpen);

  return (
    <div className="erp-optional-field">
      {!abierto ? (
        <button
          type="button"
          className="erp-optional-trigger"
          onClick={() =>
            setAbierto(true)
          }
        >
          <IconAgregar size={16} />
          {label}
        </button>
      ) : (
        <>
          <div className="erp-optional-header">
            <span>{label}</span>

            <button
              type="button"
              aria-label="Cerrar campo opcional"
              onClick={() =>
                setAbierto(false)
              }
            >
              <IconCerrar size={15} />
            </button>
          </div>

          {children}
        </>
      )}
    </div>
  );
}


interface FormActionsProps {
  children: ReactNode;
}


export function ErpFormActions({
  children,
}: FormActionsProps) {
  return (
    <div className="erp-form-actions">
      {children}
    </div>
  );
}
