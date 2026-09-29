
import {
  useEffect,
  useState,
} from "react";


import {
  obtenerRequerimientos,
} from "../../api/requerimientos";


import type {
  Requerimiento,
} from "../../types/requerimiento";


import "./Requerimientos.css";

import { NuevoRequerimiento } from "./NuevoRequerimiento";



export function Requerimientos(){

  const [
    mostrarNuevo,
    setMostrarNuevo,
  ] = useState(false);


const [
  items,
  setItems,
]=useState<Requerimiento[]>([]);



const [
  cargando,
  setCargando,
]=useState(false);



useEffect(()=>{

 void cargar();

},[]);



async function cargar(){

 setCargando(true);

 try{

  const respuesta =
    await obtenerRequerimientos();


  setItems(
    respuesta.items ?? [],
  );


 }
 catch{

  setItems([]);

 }
 finally{

  setCargando(false);

 }

}



return (

<>

{
mostrarNuevo && (
  <NuevoRequerimiento
    onGuardado={()=>{
      setMostrarNuevo(false);
      void cargar();
    }}
  />
)
}


<section className="requerimientos-card">


<div className="requerimientos-header">


<div>

<h2>
Requerimientos
</h2>


<p>
Gestiona solicitudes internas de compra.
</p>


</div>


<button
className="requerimientos-primary-button"
onClick={() => setMostrarNuevo(!mostrarNuevo)}
>
+ Nuevo requerimiento
</button>


</div>




<div className="requerimientos-filtros">


<select>

<option>
Todos los estados
</option>

<option>
BORRADOR
</option>

<option>
ENVIADO
</option>

</select>


<input
placeholder="Buscar requerimiento"
/>


</div>




{
cargando ? (

<div className="compras-empty">
Cargando requerimientos...
</div>


)

:

items.length===0 ? (

<div className="compras-empty">
No existen requerimientos registrados.
</div>

)


:

(

<table className="requerimientos-table">


<thead>

<tr>

<th>
Código
</th>

<th>
Área
</th>

<th>
Almacén
</th>

<th>
Fecha
</th>

<th>
Estado
</th>

</tr>

</thead>


<tbody>


{
items.map(
(item)=>(


<tr key={item.id}>


<td>
{item.codigo}
</td>


<td>
{item.area_nombre}
</td>


<td>
{item.almacen_nombre}
</td>


<td>
{item.fecha}
</td>


<td>

<span
className={
"requerimiento-badge " +
(item.estado_actual ?? "SIN_ESTADO").toLowerCase()
}
>
{item.estado_actual ?? "SIN ESTADO"}
</span>

</td>


</tr>


),
)

}



</tbody>


</table>

)

}


</section>

</>

);


}


