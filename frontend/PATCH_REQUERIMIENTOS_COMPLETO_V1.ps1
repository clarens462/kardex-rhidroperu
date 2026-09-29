Write-Host "================================================="
Write-Host " PATCH REQUERIMIENTOS COMPLETO V1"
Write-Host "================================================="


$root = "C:\Proyectos\kardex-rhidroperu\frontend"

Set-Location $root


Write-Host ""
Write-Host "===== BACKUP ====="


Copy-Item `
".\src\components\compras\Requerimientos.tsx" `
".\src\components\compras\Requerimientos.tsx.backup_completo_v1" `
-Force


Copy-Item `
".\src\components\compras\Requerimientos.css" `
".\src\components\compras\Requerimientos.css.backup_completo_v1" `
-Force


Copy-Item `
".\src\api\requerimientos.ts" `
".\src\api\requerimientos.ts.backup_completo_v1" `
-Force


Write-Host "BACKUP_REQUERIMIENTOS_OK"


Write-Host ""
Write-Host "===== CREANDO ARCHIVOS BASE ====="


New-Item `
-ItemType Directory `
-Force `
".\src\components\compras" |
Out-Null

Write-Host ""
Write-Host "===== ACTUALIZANDO API REQUERIMIENTOS ====="


@'
import api from "./api";


export async function obtenerRequerimientos(){

  const respuesta =
    await api.get(
      "/api/requerimientos"
    );

  return respuesta.data;

}



export async function obtenerCatalogosRequerimiento(){

  const respuesta =
    await api.get(
      "/api/requerimientos/catalogos"
    );

  return respuesta.data;

}



export async function buscarProductosRequerimiento(
  area_codigo:string,
  almacen_codigo:string,
  buscar:string
){

  const respuesta =
    await api.get(
      "/api/requerimientos/catalogos/productos",
      {
        params:{
          area_codigo,
          almacen_codigo,
          buscar,
          limite:50,
        }
      }
    );


  return respuesta.data;

}



export async function crearRequerimiento(
  datos:any
){

  const respuesta =
    await api.post(
      "/api/requerimientos",
      datos
    );


  return respuesta.data;

}



export async function enviarRequerimiento(
  id:number,
  comentario:string=""
){

  const respuesta =
    await api.post(
      `/api/requerimientos/${id}/enviar`,
      {
        comentario,
      }
    );


  return respuesta.data;

}

'@ |
Set-Content `
".\src\api\requerimientos.ts" `
-Encoding UTF8



Write-Host "API_REQUERIMIENTOS_OK"



Write-Host ""
Write-Host "===== API PROYECTOS ====="



@'
import api from "./api";


export async function obtenerProyectos(){

  const respuesta =
    await api.get(
      "/api/proyectos"
    );


  return respuesta.data;

}

'@ |
Set-Content `
".\src\api\proyectos.ts" `
-Encoding UTF8



Write-Host "API_PROYECTOS_OK"

Write-Host ""
Write-Host "===== CREANDO NUEVO REQUERIMIENTO ====="


@'
import {
  useEffect,
  useState,
} from "react";


import {
  obtenerCatalogosRequerimiento,
  buscarProductosRequerimiento,
  crearRequerimiento,
} from "../../api/requerimientos";


import {
  obtenerProyectos,
} from "../../api/proyectos";


import "./NuevoRequerimiento.css";



interface Props {

  onGuardado: () => void;

}



export function NuevoRequerimiento(
  {
    onGuardado,
  }: Props
){


  const [
    catalogos,
    setCatalogos,
  ] = useState<any[]>([]);



  const [
    proyectos,
    setProyectos,
  ] = useState<any[]>([]);



  const [
    area,
    setArea,
  ] = useState("");



  const [
    almacen,
    setAlmacen,
  ] = useState("");



  const [
    proyecto,
    setProyecto,
  ] = useState<number | null>(null);



  const [
    fecha,
    setFecha,
  ] = useState(
    new Date()
      .toISOString()
      .slice(0,10)
  );



  const [
    observacion,
    setObservacion,
  ] = useState("");



  const [
    productos,
    setProductos,
  ] = useState<any[]>([]);



  const [
    buscar,
    setBuscar,
  ] = useState("");



  const [
    detalles,
    setDetalles,
  ] = useState<any[]>([]);



  useEffect(()=>{

    void cargarInicial();

  },[]);



  async function cargarInicial(){

    const c =
      await obtenerCatalogosRequerimiento();

    setCatalogos(
      c.areas ?? []
    );


    const p =
      await obtenerProyectos();

    setProyectos(p ?? []);

  }



  async function buscarProductos(){

    if(!area || !almacen){
      return;
    }


    const resultado =
      await buscarProductosRequerimiento(
        area,
        almacen,
        buscar
      );


    setProductos(
      resultado ?? []
    );

  }



  function agregarProducto(
    producto:any
  ){

    setDetalles([
      ...detalles,
      {
        producto_id:producto.id,
        descripcion:
          producto.descripcion,
        cantidad:1
      }
    ]);

  }



  function cambiarCantidad(
    index:number,
    cantidad:number
  ){

    const copia=[
      ...detalles
    ];


    copia[index].cantidad =
      cantidad;


    setDetalles(
      copia
    );

  }



  function eliminar(
    index:number
  ){

    setDetalles(
      detalles.filter(
        (_,i)=>i!==index
      )
    );

  }



  async function guardar(){

    await crearRequerimiento({

      area_codigo:area,

      almacen_codigo:almacen,

      fecha,

      proyecto_id:
        proyecto,

      obra_frente:null,

      observacion,

      detalles,

    });


    onGuardado();

  }



  const almacenes =
    catalogos.find(
      x=>x.codigo===area
    )?.almacenes ?? [];



return (

<div className="nuevo-requerimiento-card">


<h3>
Nuevo requerimiento
</h3>


<div className="nuevo-grid">


<label>
Área

<select
value={area}
onChange={
e=>{
 setArea(e.target.value);
 setAlmacen("");
}
}
>

<option value="">
Seleccione
</option>

{
catalogos.map(
x=>(

<option
key={x.codigo}
value={x.codigo}
>
{x.nombre}
</option>

)
)
}

</select>

</label>



<label>
Almacén

<select
value={almacen}
onChange={
e=>setAlmacen(
e.target.value
)
}
>

<option value="">
Seleccione
</option>


{
almacenes.map(
x=>(

<option
key={x.codigo}
value={x.codigo}
>
{x.nombre}
</option>

)
)
}

</select>

</label>



<label>
Proyecto

<select
value={
proyecto ?? ""
}
onChange={
e=>setProyecto(
Number(e.target.value)
)
}
>

<option value="">
Sin proyecto
</option>


{
proyectos.map(
p=>(

<option
key={p.id}
value={p.id}
>
{p.nombre}
</option>

)
)
}

</select>

</label>



<label>
Fecha

<input
type="date"
value={fecha}
onChange={
e=>setFecha(
e.target.value
)
}
/>

</label>


</div>



<textarea
placeholder="Observación"
value={observacion}
onChange={
e=>setObservacion(
e.target.value
)
}
/>



<div className="productos-busqueda">

<input
placeholder="Buscar producto"
value={buscar}
onChange={
e=>setBuscar(
e.target.value
)
}
/>


<button
type="button"
onClick={
buscarProductos
}
>
Buscar
</button>


</div>



<div>

{
productos.map(
p=>(

<div
key={p.id}
className="producto-item"
>

<span>
{p.descripcion}
</span>

<button
type="button"
onClick={
()=>agregarProducto(p)
}
>
Agregar
</button>


</div>

)
)
}

</div>



<h4>
Detalle
</h4>


{
detalles.map(
(d,i)=>(

<div
key={i}
className="detalle-item"
>

<span>
{d.descripcion}
</span>


<input
type="number"
value={d.cantidad}
onChange={
e=>cambiarCantidad(
i,
Number(
e.target.value
)
)
}
/>


<button
type="button"
onClick={
()=>eliminar(i)
}
>
X
</button>


</div>

)
)
}



<button
className="guardar-requerimiento"
type="button"
onClick={
guardar
}
>
Guardar requerimiento
</button>


</div>

);


}
'@ |
Set-Content `
".\src\components\compras\NuevoRequerimiento.tsx" `
-Encoding UTF8


Write-Host "NUEVO_REQUERIMIENTO_TSX_OK"

Write-Host ""
Write-Host "===== CSS NUEVO REQUERIMIENTO ====="


@'
.nuevo-requerimiento-card {

  margin-top:20px;

  padding:24px;

  border-radius:16px;

  background:#ffffff;

  border:1px solid #dce5df;

}



.nuevo-requerimiento-card h3 {

  margin-top:0;

  color:#193b7a;

}



.nuevo-grid {

  display:grid;

  grid-template-columns:
  repeat(2,1fr);

  gap:18px;

  margin-bottom:20px;

}



.nuevo-grid label {

  display:flex;

  flex-direction:column;

  gap:8px;

  font-weight:600;

}



.nuevo-grid select,
.nuevo-grid input,
.nuevo-requerimiento-card textarea,
.productos-busqueda input,
.detalle-item input {

  height:40px;

  padding:0 12px;

  border-radius:8px;

  border:1px solid #cfd8dc;

}



.nuevo-requerimiento-card textarea {

  width:100%;

  height:90px;

  margin-bottom:20px;

}



.productos-busqueda {

  display:flex;

  gap:10px;

  margin-bottom:15px;

}



.productos-busqueda button,
.producto-item button {

  border:none;

  background:#315d89;

  color:white;

  padding:8px 14px;

  border-radius:8px;

  cursor:pointer;

}



.producto-item {

  display:flex;

  justify-content:space-between;

  padding:10px;

  margin-bottom:8px;

  background:#f7faf8;

  border-radius:10px;

}



.detalle-item {

  display:grid;

  grid-template-columns:
  1fr 120px 50px;

  gap:10px;

  align-items:center;

  margin-bottom:10px;

}



.detalle-item button {

  border:none;

  background:#dc2626;

  color:white;

  border-radius:8px;

}



.guardar-requerimiento {

  margin-top:20px;

  border:none;

  background:#39704c;

  color:white;

  padding:12px 24px;

  border-radius:10px;

  font-weight:700;

  cursor:pointer;

}



@media(max-width:800px){

  .nuevo-grid {

    grid-template-columns:1fr;

  }

}

'@ |
Set-Content `
".\src\components\compras\NuevoRequerimiento.css" `
-Encoding UTF8



Write-Host "NUEVO_REQUERIMIENTO_CSS_OK"



Write-Host ""
Write-Host "===== INTEGRANDO EN REQUERIMIENTOS ====="


$path =
".\src\components\compras\Requerimientos.tsx"


$texto =
Get-Content `
$path `
-Raw `
-Encoding UTF8



if(
-not (
$texto -match "NuevoRequerimiento"
)
){

$texto =
$texto.Replace(
'import "./Requerimientos.css";',
'import "./Requerimientos.css";`nimport { NuevoRequerimiento } from "./NuevoRequerimiento";'
)

}



if(
-not (
$texto -match "mostrarNuevo"
)
){

$texto =
$texto.Replace(
'export function Requerimientos(){',
'export function Requerimientos(){`n`nconst [mostrarNuevo,setMostrarNuevo]=useState(false);'
)

}



$texto =
$texto.Replace(
'
<button
className="requerimientos-primary-button"
>',
'
<button
className="requerimientos-primary-button"
onClick={() => setMostrarNuevo(!mostrarNuevo)}
>'
)



$texto =
$texto.Replace(
'
</div>

<div className="requerimientos-filtros">',
'
</div>

{
mostrarNuevo && (
<NuevoRequerimiento
onGuardado={()=>{
setMostrarNuevo(false);
void cargarRequerimientos();
}}
/>
)
}

<div className="requerimientos-filtros">'
)



Set-Content `
$path `
$texto `
-Encoding UTF8



Write-Host "REQUERIMIENTOS_INTEGRACION_OK"



Write-Host ""
Write-Host "===== BUILD ====="

npm run build


Write-Host ""
Write-Host "================================="
Write-Host "REQUERIMIENTOS_COMPLETO_V1_OK"
Write-Host "================================="
