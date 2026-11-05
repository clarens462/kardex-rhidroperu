import {
  useState,
  useId,
  cloneElement,
  isValidElement,
} from "react";

import type {
  ReactNode,
  ReactElement,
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
  error?: string;
  children: ReactNode;
  className?: string;
}


export function ErpField({
  label,
  required = false,
  hint,
  error,
  children,
  className = "",
}: FieldProps) {
  const fieldId = useId();
  const directControl = isValidElement(children) && ['input', 'select', 'textarea'].includes(String(children.type));
  const control = children as ReactElement<{ id?: string; required?: boolean; 'aria-invalid'?: boolean; 'aria-describedby'?: string }>;
  const controlId = directControl ? control.props.id ?? fieldId : undefined;
  const descriptions = [directControl ? control.props['aria-describedby'] : undefined, hint ? `${fieldId}-hint` : undefined, error ? `${fieldId}-error` : undefined].filter(Boolean).join(' ') || undefined;
  return (
    <label
      htmlFor={controlId}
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

      {directControl ? cloneElement(control, { id: controlId, required: control.props.required ?? required, 'aria-invalid': error ? true : control.props['aria-invalid'], 'aria-describedby': descriptions }) : children}

      {hint && (
        <small className="erp-field-hint" id={`${fieldId}-hint`}>
          {hint}
        </small>
      )}
      {error && <small className="erp-field-error" id={`${fieldId}-error`} role="alert">{error}</small>}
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
