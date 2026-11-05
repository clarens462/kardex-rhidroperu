export const dineroHistorial = (value: string | number | null) => value === null ? 'No registrado' : new Intl.NumberFormat('es-PE', { style: 'currency', currency: 'PEN' }).format(Number(value));
