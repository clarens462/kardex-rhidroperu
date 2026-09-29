$ErrorActionPreference="Stop"

Write-Host "======================================"
Write-Host " PATCH REQUERIMIENTOS UI V22"
Write-Host "======================================"


$file = ".\src\components\compras\NuevoRequerimiento.tsx"


Copy-Item `
$file `
"$file.backup_ui_v22" `
-Force


Write-Host "BACKUP_OK"



$text = Get-Content `
$file `
-Raw



# LABELS PRINCIPALES

$text = $text -replace `
'<label>\s*Area',
'<div className="nuevo-field">
<label>
Area'


$text = $text -replace `
'</select>\s*</label>',
'</select>
</div>'



# OBSERVACION

$text = $text -replace `
'<textarea',
'<div className="nuevo-field">

<label>
Observacion
</label>

<textarea'



$text = $text -replace `
'</textarea>',
'</textarea>

</div>'



# BUSCADOR PRODUCTOS

$text = $text -replace `
'<div>\s*<input\s*placeholder="Buscar producto"',
'<div className="nuevo-products">

<h4>
Productos solicitados
</h4>

<div className="nuevo-search">

<input
placeholder="Buscar producto"'



# BOTON BUSCAR

$text = $text -replace `
'</button>\s*</div>\s*\{\s*productos.map',
'</button>

</div>

productos.map'



# PRODUCTOS

$text = $text -replace `
'<div\s*key=\{p.id\}',
'<div className="nuevo-product-row"
key={p.id}'



# DETALLES

$text = $text -replace `
'<h4>\s*Detalles\s*</h4>',
'<h4>
Detalles
</h4>

<div className="nuevo-detail-list">'



# BOTON FINAL

$text = $text -replace `
'<button\s*type="button"\s*onClick=\{\s*guardar\s*\}',
'<div className="nuevo-actions">

<button
type="button"
onClick={
guardar
}'



$text = $text -replace `
'Guardar requerimiento\s*</button>\s*</div>\s*\);\s*\}',
'Guardar requerimiento
</button>

</div>

</div>

);

}'



Set-Content `
$file `
$text `
-Encoding UTF8



Write-Host "JSX_UI_V22_OK"



npm run build



Write-Host "======================================"
Write-Host " REQUERIMIENTOS_UI_V22_OK"
Write-Host "======================================"

