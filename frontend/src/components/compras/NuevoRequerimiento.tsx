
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


import {
  IconBuscar,
} from "../../ui/iconBank";


import "./NuevoRequerimiento.css";



interface Props {
  onGuardado: () => void;
}



export function NuevoRequerimiento(
{
 onGuardado,
}:Props
){


const [catalogos,setCatalogos]=useState<any[]>([]);

const [proyectos,setProyectos]=useState<any[]>([]);

const [area,setArea]=useState("");

const [almacen,setAlmacen]=useState("");

const [proyecto,setProyecto]=useState<number|null>(null);

const [fecha,setFecha]=useState(
 new Date().toISOString().slice(0,10)
);

const [observacion,setObservacion]=useState("");

const [buscar,setBuscar]=useState("");

const [productos,setProductos]=useState<any[]>([]);

const [detalles,setDetalles]=useState<any[]>([]);

const [buscando,setBuscando]=useState(false);



useEffect(()=>{

 void cargar();

},[]);



async function cargar(){

 const c =
 await obtenerCatalogosRequerimiento();


 setCatalogos(
  c.areas ?? []
 );


 const p =
 await obtenerProyectos();


 setProyectos(
  p ?? []
 );

}



useEffect(()=>{


 if(
  !buscar.trim() ||
  !area ||
  !almacen
 ){

  setProductos([]);

  return;

 }



 const timer =
 setTimeout(()=>{

  void buscarProductos();

 },400);



 return ()=>clearTimeout(timer);



},[
 buscar,
 area,
 almacen
]);





async function buscarProductos(){


 setBuscando(true);


 try{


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
 finally{

 setBuscando(false);

 }


}





function agregarProducto(
 producto:any
){


 const existe =
 detalles.some(
 x=>x.producto_id===producto.id
 );


 if(existe){
  return;
 }



 setDetalles([

 ...detalles,

 {

 producto_id:producto.id,

 codigo:producto.codigo,

 descripcion:producto.descripcion,

 unidad:producto.unidad,

 cantidad:1

 }

 ]);


}





async function guardar(){


 await crearRequerimiento({

 area_codigo:area,

 almacen_codigo:almacen,

 fecha,

 proyecto_id:proyecto,

 obra_frente:null,

 observacion,

 detalles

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
(x:any)=>(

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





<label className="nuevo-full">

Observación


<textarea

value={observacion}

onChange={
e=>setObservacion(
e.target.value
)
}

/>


</label>






<section className="requerimiento-productos">


<div className="requerimientos-section-title">

<div>

<strong>
Productos solicitados
</strong>

<span>
Busca y agrega productos al requerimiento.
</span>


</div>

</div>





<div className="requerimientos-search">

<IconBuscar size={18}/>


<input

type="search"

value={buscar}

disabled={
 !area || !almacen
}

placeholder={
  area && almacen
    ? "Buscar por código, descripción o marca"
    : "Seleccione área y almacén para buscar productos"
}


onChange={
e=>setBuscar(
e.target.value
)
}

/>


</div>





{
buscando && (

<span>
Buscando...
</span>

)

}






<div className="requerimientos-product-list">


{
productos.map(
producto=>(


<button

type="button"

key={producto.id}

className="requerimientos-product"

onClick={
()=>agregarProducto(producto)
}

>


<div>

<strong>
{producto.codigo}
</strong>


<span>
{producto.descripcion}
</span>


<small>
{producto.marca || "Sin marca"}
{" · "}
{producto.unidad}
</small>


</div>


<strong className="producto-add">
+
</strong>


</button>


)
)
}



</div>



</section>





<section>


<h4>
Detalle
</h4>



{
detalles.map(
(d,i)=>(


<div
className="detalle-requerimiento"
key={i}
>


<div>

<strong>
{d.codigo}
</strong>


<span>
{d.descripcion}
</span>


</div>



<input

type="number"

value={d.cantidad}

onChange={
e=>{

const copia=[...detalles];

copia[i].cantidad=
Number(e.target.value);

setDetalles(copia);

}

}

/>


</div>


)
)

}



</section>




<button

type="button"

className="nuevo-guardar"

onClick={guardar}

>

Guardar requerimiento

</button>



</div>

);


}

