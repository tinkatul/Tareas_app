# Tareas Widget

Lista de tareas flotante, con el mismo estilo que el monitor de Abaqus.

## Instalar
1. Copiá `tareas_widget.pyw` a una carpeta fija, por ejemplo `C:\Herramientas\Tareas\`.
2. Abrilo con doble clic. No hace falta instalar nada más, solo Python.
3. Para que arranque con Windows: **⚙ → "Iniciar con Windows"**. Arranca oculto.
4. Para tener el ícono junto al reloj (en la bandeja, sin botón en la barra de tareas) hace falta instalar una librería:
   ```
   py -m pip install pystray pillow
   ```
   Sin esa librería, el ícono queda en la barra de tareas. En ⚙ → Ícono elegís dónde va: junto al reloj, en la barra de tareas o en ningún lado (en ese caso se usa solo Ctrl+Alt+T).

Las tareas se guardan en `tareas.json`, en la misma carpeta.


**Actualizar:** clic derecho en la barra → **Buscar actualización…** Baja la última versión del GitHub, guarda la actual como `tareas_widget.anterior.pyw` y se reinicia sola. El widget también se fija solo cada 6 horas: si hay una nueva, el menú dice **⬆ Actualizar a la …**. Solo lee el archivo del programa; no sube nada ni toca tus datos.

## Uso
| Acción | Cómo |
|---|---|
| Tarea rápida | Elegí el color con los puntitos de abajo, escribí y apretá Enter |
| Tarea con fecha rápida | `Llamar a Juan @mañana 10:00` · `@hoy` · `@15/12 18:00` · `@+3` |
| Tarea con más opciones | El botón **+** o **…** |
| Marcar como hecha | Clic en el cuadrito ☐ |
| Editar | Doble clic sobre la tarea |
| Mover de color, posponer o borrar | Clic derecho sobre la tarea |
| Mover el widget | Arrastrá la barra de título |
| Cambiar el ancho | Rueda del mouse sobre la barra |
| Plegar todo el widget (solo la barra) | Clic en "▾ TAREAS". Para moverlo, arrastrá desde ahí igual |
| Ocultar / mostrar | **—** o Esc para ocultar · **Ctrl+Alt+T** desde cualquier programa · clic en el ícono junto al reloj · o volver a abrir el `.pyw` |
| Plegar / desplegar una lista | Clic en su título (▾ abierta, ▸ plegada). Plegada muestra cuántos avisos tiene y el próximo vencimiento |
| Plegar o desplegar todas | Clic derecho en la barra → Plegar / Desplegar todas las listas |
| Más opciones | Clic derecho en la barra o en un título de categoría |
| Ver los avisos pendientes | Clic en la campanita 🔔 |
| Elegir la fecha | En la ventana de la tarea, clic en el campo de la fecha o en 📅: se abre un almanaque (‹ › o la rueda para cambiar de mes). También se puede escribir |
| Tareas que se repiten | Van juntas en la lista **HABITUALES** (las tuyas con ↻ y los eventos repetidos de Google). Cada una conserva su color de categoría. Se apaga en ⚙ → General |
| Tareas lejanas | Lo que vence después de los próximos 14 días queda plegado al final de cada lista ("▸ +2 más adelante"): clic para verlo. Los días se cambian en ⚙ → General (0 = mostrar todo) |
| Avisos de una tarea | La 🔔 junto a la fecha (con número si quedan varios). Pasá el mouse para ver cuándo avisa; clic para cambiarlos |
| Sacar las completadas | Solas: cada día nuevo se van las tildadas de días anteriores (⚙ → General, se puede apagar). Todas ya: clic derecho en la barra → **Borrar completadas** |

En ⚙ se cambian los nombres y colores de las 4 categorías.

**Esc** cierra Ajustes y cualquier ventanita (sin guardar, como Cancelar).

## Notas ✎

Cada tarea y cada ítem del día tiene un **✎** a la derecha (gris si no tiene notas, amarillo si tiene). Clic: se abre una ventanita para leer y escribir las notas. Abajo hay una **nota rápida**: escribís y Enter, y se agrega al final con fecha y hora ("06/12 12:57 · Juan no atendió"). Se guarda al cerrar (o con **Guardar**). Las notas se comparten entre tus PCs como el resto.

## Lista del día (HOY)
Arriba de todo, en verde agua, para el detalle del día a día: cosas chicas, sin fecha ni avisos.
- Escribí en **"+ agregar al día…"** y apretá Enter. El cursor queda ahí para seguir cargando una tras otra.
- Clic en ☐ para tildar. Doble clic en el texto para editarlo.
- Clic derecho en un ítem: Pasar a mañana · Convertir en tarea importante (pasa a un color) · Eliminar.
- **Cada día arranca una lista nueva**: lo que no tildaste pasa solo al día siguiente, con la marca ↻ y la fecha de origen. En el día anterior queda como "→ pasó al día siguiente".
- **◀ ▶** para ver los días anteriores. Se guardan los últimos 150 días.
- Clic en el título **HOY** para plegar o desplegar la sección.
- **En Google Calendar cada día es un solo evento de todo el día**, por ejemplo "📋 Día 04/12 · 3/7 hechas", con la lista completa (☑ / ☐) en la descripción. No figura como "ocupado". Se puede desactivar en ⚙.
- **En Google Tasks** cada ítem del día es una tarea con casilla, dentro de la **lista principal** de tu cuenta (en ⚙ se puede cambiar a una lista aparte, "HOY · Tareas Widget"). Así, lo que cargues desde Calendar o Tasks sin elegir lista llega solo al widget. Las tareas de esa lista con fecha de hoy o sin fecha aparecen en HOY. Desde el celular (app Google Tasks o Google Calendar) podés tildar, destildar, renombrar, borrar o agregar ítems nuevos, y aparecen en el widget. Lo que hacés en el widget también va a Google Tasks. Los cambios del celular llegan en la próxima sincronización: cada 5 minutos, o al instante con clic derecho → Sincronizar ahora.
  - Para activarlo, una sola vez: habilitá la **Google Tasks API** en https://console.cloud.google.com/apis/library/tasks.googleapis.com (en el mismo proyecto) y después **⚙ → Conectar / autorizar**, tildando **todas** las casillas de permisos.

**Orden de HOY = orden del plan**: lo que está en el plan aparece en la lista de HOY en el mismo orden que en el Gantt (si lo cambiás en el Gantt, cambia en la lista). Y al revés: **arrastrá un ítem de HOY** para arriba o para abajo (aparece una línea donde va a caer) y cambia también en el plan.

**Tipo de labor**: lo nuevo que cargás (tarea o ítem del día) arranca con el tipo que le pusiste a la última ficha (se cambia en la ficha, como siempre).

## Plan del día ▦ (fichas y Gantt)
Botón **▦** de la barra (o clic derecho en la barra → Plan del día). Abre una ventana aparte con dos vistas:

**Fichas**: cada tarea es un cuadradito con su **sigla** (para reconocerla de un vistazo, y hacer el ejercicio de acordarse qué es).
- El **color** es el de su categoría y el **marco** depende del **tipo** de actividad: punteado = traslado, zigzag = labor física, esquinas = trabajo en compu, doble = estudio, carpeta (pestaña arriba) = organización (trámites, buscar productos, precios, pasajes…), redondo = relajación. Los tipos se cambian en **Tipos…** (nombre y marco; se pueden agregar más).
- **Número rojo**: el orden en que conviene hacerlas. **Tachada**: hecha.
- **Flecha roja**: empieza al terminar la otra. **Línea turquesa**: empiezan juntas.
- A la derecha, la tablita de **Referencias** (sigla → tarea). Se pliega con ▸.
- Pasando el mouse por una ficha, abajo se ve qué es, cuánto dura, su valor y su horario.

**Gantt**: tabla con **importancia (1-4) × urgencia (1-3) = valor**, duración y horario, más las barras en el tiempo.
- Se ordena solo: primero lo que otras necesitan que esté terminado, después mayor valor (si empatan, la más corta).
- Una tarea que destraba a otra más importante **hereda su prioridad**: si CA vale 12 y depende de AT, AT pasa adelante para que CA empiece cuanto antes.
- **Agrupar por tipo** (casilla de arriba): pone seguidas las tareas del mismo tipo (por ejemplo, todos los trámites de traslado juntos, para aprovechar la salida). Primero va el grupo que tiene la tarea de mayor valor (lista para empezar); si empatan, decide el orden de la lista de **Tipos…** (se reordena con ▲▼). Las dependencias se respetan igual.
- **Orden a mano**: arrastrá una ficha (o un renglón del Gantt) al lugar que quieras; también clic derecho → **Mover a la posición** → número. Desde ese momento manda tu orden (por encima del valor y de agrupar por tipo), pero las dependencias se respetan: si ponés primero algo que depende de otra, esa otra pasa justo delante. El botón naranja **↺ Orden automático** vuelve al orden por valor. El orden a mano es de ese día.
- **Arranque**: a qué hora empezás (**ahora** pone la hora actual).
- **Preparación**: el rato para armar el plan, al principio.
- **Setup**: minutos entre una tarea y la siguiente (el circulito antes de cada barra). Cada tarea puede tener el suyo.
- **Imprevistos**: un **%** de lo que dura cada tarea, según su importancia. El número que ponés es para importancia 4; las de 3 llevan 3/4 de eso, las de 2 la mitad y las de 1 un cuarto (con 10 %: 10 · 7,5 · 5 · 2,5 %). Admite decimales. Al lado se ve el total del día ("= 34 min"). Es la parte rayada al final de cada barra; pasando el mouse por una tarea (o justo por lo rayado), abajo dice cuántos minutos le tocan, con qué % y de qué hora a qué hora.
- La columna **Tipo** muestra el marquito de cada tarea. Con "Agrupar por tipo", una línea más gruesa separa los grupos.
- **+ Pausa**: tiempo muerto en gris (almuerzo, descanso, mate…), sin crear una tarea. Puede ser **a una hora fija** (si a esa hora hay una tarea en curso, empieza al terminarla) o **después de una tarea**. No lleva imprevistos ni setup, y la tarea que sigue a una pausa tampoco lleva setup. Doble clic o clic derecho para editarla o borrarla. Son del día: mañana arrancás sin pausas.
- **+ Surgió**: para algo que apareció en el día sin estar planificado (una llamada, una consulta, un imprevisto). Sale en **rojo**, viene puesto como que **termina ahora** (para anotarla cuando la terminaste: cambiás la duración y el comienzo se acomoda solo). En cualquier pausa podés poner **"A las"** o **"termina a las"**: lo último que tocás manda y **empieza en punto** (lo que esté en curso se corta y sigue después); el resto del plan se corre solo. Abajo se suma aparte ("surgió …"). Queda **siempre a su hora** (es algo que ya pasó: no se corre aunque cambies el arranque o reorganices). Si la anotás al terminarla queda **hecha ✔**; si no, clic derecho → **Marcar hecha ✔**, o la casilla **Hecha ✔** al editarla.
- **+ Traslado**: igual que la pausa pero en **rojito suave**, para el tiempo de viaje entre una cosa y otra (ida, vuelta…) sin crear una tarea. Por defecto va inmediatamente después de la tarea que elijas. Es aparte del **tipo** Traslado de las fichas, que sigue estando.
- **Guardados ▾** (arriba a la derecha): **3 lugares** para guardar un plan y volver a usarlo (por ejemplo "Día de trabajo", "Día de partido"). Guarda arranque, imprevistos, setup, preparación, agrupar por tipo, las tareas del plan, las pausas, los traslados y los hitos (con lo de antes). Al cargarlo, las tareas del día se buscan por el nombre (cada día son ítems nuevos) y las que no estén se saltean; las pausas que iban después de una tarea que hoy no está quedan a la hora que tenían. Los guardados se comparten entre tus PCs.
- **Deshacer**: **Ctrl+Z** (o el botón **↶** de arriba) deshace el último cambio del plan; **Ctrl+Y** lo rehace. Guarda los últimos 50 cambios mientras la ventana del plan está abierta.
- **Barras del Gantt con el mouse**:
  - **Arrastrá una barra** a la izquierda o derecha para **fijarla a esa hora** (de a 5 min). Queda con una marquita blanca arriba; el resto del plan se acomoda alrededor (el hueco que quede se ve como libre). Para que vuelva a ser automática: **clic en la marquita blanca**, clic derecho → **Soltar el horario fijo**, o arrastrala **verticalmente** a otro lugar de la lista (al cambiarla de lugar deja de tener hora fija). Un toquecito sin mover (menos de 5 min) no la fija. Los horarios fijos son de ese día.
  - Una barra fijada **igual respeta sus dependencias** y no se pisa con la anterior: si lo que tiene que terminar antes no llega, se corre lo justo y el horario queda en **naranja** (pasando el mouse dice cuánto se corrió y por qué). Lo que ella necesita se pone primero.
  - **Arrastrá el borde derecho** para cambiar la **duración** (de a 1/4 h; con Shift, de a 5 min).
- **Fijar el comienzo sin arrastrar**: clic derecho en la barra → **Fijar el comienzo a las HH:MM** (la hora que tiene ahora), o doble clic → **Empieza a las** para poner otra hora.
- **Soltar todos los horarios fijos**: clic derecho en una barra del Gantt → **Soltar TODOS los horarios fijos** (si hay más de uno): todas vuelven a horario automático y se van las marquitas blancas y los ⚠ de "se corrió".
- **Preparación del plan** se muestra solo mientras el plan no está reorganizado: si reorganizaste después del arranque, ya pasó y no aparece (el Gantt arranca en lo primero que hay).
- **Antes del Arranque**: si reorganizás desde ahora y el Arranque es más tarde (por ejemplo, quedó el de otro día), lo pendiente empieza ahora igual. Y una barra que arrastrás antes del Arranque, si es lo primero, queda a esa hora.
- **Terminaste algo antes de tiempo**: si tildás (o ponés 100 %) una tarea cuyo horario todavía no llegó, pasa arriba de todo, antes de ahora (terminando a la hora en que la tildaste), y lo que falta se reorganiza desde ahora: no ocupa su lugar viejo ni demora a las demás. Las hechas muestran **100%**.
- **Avance (%)**: clic derecho sobre una tarea del plan → **Avance** → 10 %, 25 %, 50 %… En el Gantt la barra se llena hasta ese punto (lo que falta queda más apagado) y al lado dice el porcentaje; en las fichas aparece una barrita abajo. 100 % la marca como hecha.
- Los **circulitos** al comienzo de algunas barras son el **setup**: el tiempo de preparación entre una tarea y la siguiente (el valor de "Setup" de arriba, o el de cada ficha). Después de una pausa no se pone.
- **Partir una tarea**: en la ficha (doble clic), tildá **"Se puede partir"**. Entonces una pausa con hora (por ejemplo el almuerzo a las 13:00), un hito o una barra fija la **cortan** y la tarea **sigue después** con lo que le falta. Puede quedar en 2 o más partes: se ven como "Tensegrity (1/2)", "Tensegrity (2/2)" con el mismo número de orden. Sin tildar, la tarea no se corta (la pausa espera a que termine).
  - También se puede marcar en la **pausa**: en una pausa con hora (por ejemplo el almuerzo), tildá **"Empezar en punto"**: lo que esté en curso a esa hora (una tarea, aunque no tenga "Se puede partir", o una pausa / tarea espontánea) se corta y sigue después. El botón rápido **Almuerzo** ya lo tilda.
  - Para **llenar justo hasta el traslado** sin pasarse: en la tarea, "Depende de" → Traslado → **termina cuando empieza**. Se estira hasta el traslado y, si en el medio hay una pausa con hora (almuerzo), queda partida: antes y después del almuerzo.
- **Termina cuando empieza** (en la ficha, "Depende de"): la tarea se **estira** para ocupar todo el tiempo disponible hasta que empiece la otra. Sirve con algo que tenga hora fija: un traslado o tarea antes de un hito, el hito mismo, o una barra fijada. Se ve con una flecha naranja punteada y ↦ en la duración.
- **+ Hito** (dorado): un momento fijo, por ejemplo **"En cancha" a las 14:45** (con duración opcional, como la del partido). Lo que le ponés **antes** se arma **para atrás** desde esa hora: primero agregás el traslado (queda pegado al hito), después lo que tengas que hacer antes (cada cosa que agregás va más temprano). Se ordena con ▲▼ en el mismo hito.
  - Para sumar algo: en el hito → **+ Traslado** o **Agregar antes**; o clic derecho sobre una tarea, pausa o traslado → **Poner antes de ◆ …**; o en un traslado/pausa nuevo elegí **Cuándo → Antes de ◆ …** (los traslados nuevos ya vienen así si hay un hito).
  - El resto del plan sigue hacia adelante y deja ese bloque libre: lo que no entra antes pasa a después del hito, y el hueco que sobra se ve como **libre**. Abajo dice a qué hora tenés que arrancar lo de antes, y si no llegás aparece en **rojo** cuánto te falta.
- **Hora de comienzo y/o de fin de una tarea**: doble clic en la tarea → **Empieza a las** / **termina a las** (vacío = automático). Con las dos, dura lo que hay entre medio; con solo el fin, se arma para atrás desde ahí. Arrastrar la barra también la fija (y si tenía fin, se corre entero). Clic derecho → "Soltar el horario fijo" la vuelve a automático.
- El botón **ahora** de Arranque sirve para arrancar el día: si ya hay tareas hechas o con avance, en vez de mover el arranque hace "Reorganizar desde ahora".
- **⟳ Reorganizar desde ahora** (al lado de Arranque): si el día se atrasó, lo que no está hecho pasa a empezar desde este momento. Lo tildado queda **antes de ahora**, a la hora en que lo tildaste (si lo tildaste antes de esta versión, todo seguido terminando a esa hora, sin pisar pausas); lo que está **a medias** (con % de avance) queda cruzando la línea de ahora: la parte hecha antes y lo que falta después. Mientras está puesto, nada pendiente puede empezar antes de esa hora (aunque lo arrastres). Volvé a tocarlo ("actualizar") para ponerlo en la hora nueva; **✕** lo saca y vuelve al plan desde el arranque. Con **auto** tildado se reorganiza solo cada minuto (siempre desde la hora actual); tocar el botón lo deja fijo en ese minuto. En **auto** no hace falta ir cargando el avance: la tarea que estás haciendo (la que el plan pone ahora) queda **en curso** desde que empezó y el tiempo que pasa cuenta como avance (en el Gantt dice **▶ 40%**); no vuelve a empezar cada minuto ni se marca atrasada. Si se pasa de su duración, se estira de a poco (siempre le quedan 5 min). Al tildarla, la siguiente pasa a estar en curso desde ese momento. Si destildás **auto**, lo que llevaba queda guardado como su avance.
- **Medir en el Gantt**: **Ctrl+clic** en un punto y **Ctrl+clic** en otro (o Ctrl+arrastrar): aparecen dos líneas turquesa con una flecha y el tiempo entre ellas ("1 h 25   10:15–11:40"). Se pega a los bordes de las barras y a la línea de ahora si estás cerca. **Esc** la borra.
- **Alarma antes de un traslado o de un hito**: en el diálogo del traslado, de la pausa o del hito, **Alarma: N min antes** (botones 5 · 10 · 15 · 30, o "sin"). Los traslados nuevos vienen con 10 min. Cuando llega el momento suenan unos pitidos (siempre, aunque el sonido de notificaciones esté apagado), titila el widget y aparece un cartel con **faltan mm:ss** (Listo · Avisame en 5 min · Ver plan). Además, arriba en el widget queda la **cuenta regresiva** al próximo que tenga alarma (blanca, naranja desde la alarma, roja los últimos 2 min); clic abre el plan, × la oculta (vuelve sola cuando suena la alarma, o clic derecho en la barra de arriba del widget → **Volver a mostrar la cuenta regresiva**). Con la ventana del plan abierta, además aparece arriba una **franja naranja** con la cuenta (roja los últimos 2 min) y su botón **Listo**. El cartel se puede **mover arrastrándolo** (de cualquier parte que no sea un botón) y el próximo aparece donde lo dejaste. El cartel queda siempre adelante (también de la ventana del plan) y sigue al plan: si cambiás la hora del traslado, cambia la hora y la cuenta; si lo pasás para mucho más tarde, se cierra y vuelve a avisar cuando corresponda. Usa la hora que da el plan (si se corre, la alarma se corre con él), aunque la ventana del plan esté cerrada.
- **Fondo verde suave** en el Gantt: el tiempo que ya pasó (hasta la línea de ahora), desde arriba hasta el hito.
- **Rayado oscuro con borde naranja** en una barra (y el nombre de la tarea en naranja con ⚠ en el horario): es la parte que ya tendría que haber pasado y no está tildada (lo hecho con % de avance no se raya).
- **⚠ en naranja**: algo que tenía hora (una tarea fijada, un almuerzo) quedó **más tarde** de lo que pusiste, o una tarea que "termina cuando empieza" otra se pasa de esa hora. Pasando el mouse dice cuánto y por qué.
- **Pausa con hora** (el almuerzo a las 13:00): antes de esa hora no se arranca algo que no termina a tiempo; va primero lo que entra y, si no entra nada y faltan 20 min o menos, queda ese rato **libre** y la pausa empieza en punto. Con **"Empezar en punto"** tildado, empieza a su hora sí o sí.
- **Duración FIJA o LIBRE** (columna **F/L** del Gantt; clic para cambiarla, o clic derecho → "Duración FIJA/LIBRE"): las **fija** duran lo que les pusiste; las **LIBRE** se estiran o se acortan **todas en la misma proporción** para que el día cierre: que todo entre antes del hito sin llegar tarde, y que no quede hueco libre. Si sobra tiempo no se tocan. La duración ajustada se ve en verde y, pasando el mouse, dice "de X a Y".
- Abajo dice cuánto suma todo y **a qué hora terminás**. La línea naranja punteada es la hora actual.

Cómo se usa:
1. **+ Tareas** y tildás las que van hoy (sirven las de cualquier categoría y las de HOY). También: clic derecho sobre una tarea → **Agregar al plan de hoy**. O más rápido: el cuadradito **▦** a la derecha de cada tarea y de cada ítem de HOY (gris = afuera, turquesa = en el plan; otro clic lo saca).
2. **Doble clic** en una ficha (o renglón del Gantt): sigla, tipo, importancia, urgencia (**doble clic en un número** lo elige y guarda la ficha; lo mismo en los botones de duración), duración **en horas** (`1/4`, `1/2`, `3/4`, `1`, `1 1/4`, `1,5`, o los botones; en minutos: `20 min`), setup propio y de cuáles depende ("empieza después de" o "empieza junto con").
3. Clic derecho en una ficha: marcar hecha o quitar del plan. En el Gantt, clic en el número o la sigla la tilda.

Son las mismas tareas del widget: lo que tildás en el plan se tilda en el widget (y en Google), y viceversa.

## Tareas que se repiten ↻
- En la ventana de la tarea (**+** o doble clic), **Repetir**: cada día, días hábiles (lun a vie), cada semana, cada mes o cada N días.
- Al tildarla como hecha, **aparece sola la próxima** con la nueva fecha y los mismos avisos. La hecha queda tachada como historial.
- Si te atrasaste (por ejemplo, una diaria que no tildaste en 3 días), la próxima va a la siguiente fecha futura, no a una ya pasada.
- "Cada mes" respeta el día: si es el 31, en febrero cae el 28 y en marzo vuelve al 31.
- ¿La tildaste sin querer? Destildala: se borra la próxima que se había creado.
- También funciona si la tildás en Google Calendar (✔) o desde el mensajito del aviso.
- **En Google Calendar queda como evento repetido** (se ven todas las repeticiones futuras). Al tildarla en el widget, la serie arranca desde la próxima y la que hiciste queda en el calendario como "✔ …" suelto, en su fecha.
- Las que se repiten llevan **↻** al lado de la fecha. Para que deje de repetirse: Repetir → "No se repite".
- Los eventos repetidos que vienen de Google se repiten desde Google (no tienen esta opción).

## Avisos
- Cada tarea puede tener **varios avisos** antes de vencer, por ejemplo 1 día antes + 2 h antes + 15 min antes. Además siempre avisa cuando vence.
- En la ventana de la tarea: escribí el anticipo (`30`, `45m`, `2h`, `1h30`, `3d`) y apretá **+ Agregar**, o usá los botones 15m / 1h / 3h / 1d / 1 sem. Con la **×** de cada aviso lo sacás.
- **Avisos después de vencer:** tocá **antes ⇄** (pasa a **después ⇄**) y agregá, por ejemplo, 5d: si la tarea sigue sin tildar 5 días después de su fecha, te vuelve a avisar. Se ven en color ámbar. (A Google Calendar solo se suben los de antes.)
- Los avisos que reciben las tareas nuevas se configuran en ⚙ → "Avisos por defecto".
- El aviso es un mensajito abajo a la derecha con sonido. La barra parpadea con el color de la tarea y el widget aparece aunque esté oculto.
- Desde el mensajito podés marcarla como hecha o posponerla (+10 min, +1 h, Mañana).
- Si cerrás el widget con **×** no hay avisos. Para que siga avisando, ocultalo con **—**.

## Temporizador ⏱
- Botón **⏱** de la barra: 5, 10, 15, 25, 45 o 60 min, "Otro tiempo…" (`25`, `1h30`, `90s`, `10:30`) o **cronómetro**.
- Hay **dos temporizadores que pueden correr a la vez**: el **general** (botón ⏱ de la barra) y el **de una tarea** (clic derecho en la tarea). Cada uno tiene su franja.
- Clic derecho sobre una tarea → ⏱ Temporizador: el tiempo que corre se **suma a la tarea**, y queda indicado al lado (por ejemplo ⏱ 1h15).
- Mientras corre aparece una franja con el reloj. Clic en el reloj o en ❚❚ para pausarlo, **+5** suma 5 minutos y **■** lo detiene.
- Cuando termina: suena 3 veces, la barra parpadea y aparece un mensajito con **Repetir**, **+5 min** y **Tarea hecha**.
- Si cerrás el widget, el temporizador sigue contando. Si termina con el widget cerrado, avisa la próxima vez que lo abras.

## Mail (opcional)
En ⚙ → Mail. Para Gmail:
- Servidor `smtp.gmail.com`, puerto `587`.
- Usá una **contraseña de aplicación**, no tu contraseña normal. Se crea en https://myaccount.google.com/apppasswords (necesitás tener activada la verificación en 2 pasos).
- Para que una tarea mande mail, tildá "Enviar mail" en esa tarea.
- La contraseña queda guardada en texto plano en `tareas_config.json`. Por eso conviene una contraseña de aplicación: la podés revocar cuando quieras.

## Google Calendar (opcional)

Si Google dice **"se venció la autorización"** (invalid_grant): ⚙ → Conectar / autorizar. Si te pasa cada 7 días, es porque la app de Google Cloud está en modo **Prueba**: en console.cloud.google.com → Pantalla de consentimiento de OAuth (o Google Auth Platform → Público) → **Publicar app**, y autorizá de nuevo (va a decir "app no verificada": Configuración avanzada → Ir a…). Si dice que falta habilitar una API (Drive, Calendar, Tasks), el cartel trae el enlace para habilitarla.

El **⟳** al lado del nombre indica que la tarea está en Google Calendar. Al **eliminar** un evento que se repite en Google te pregunta: **esta y todas las siguientes** (corta la serie en Google; las fechas pasadas quedan), **solo esta fecha**, o **sacarla del widget** (en Google queda igual y no se trae más). Siempre hay **Cancelar**.

Los **cumpleaños** y los eventos que crea Gmail (vuelos, reservas) Google no deja modificarlos: si los tildás o los cambiás en el widget, el cambio queda solo en el widget y no sale ningún error.

El archivo **tareas_error.log** anota cada error repetido una sola vez por hora, y cuando pasa de 2 MB lo renombra a .viejo y empieza otro.

Si se corta internet un rato (wifi, VPN, la PC que se despierta), no aparece ningún cartel: arriba dice "GCal: sin conexión, reintenta" y vuelve a probar sola a los 2 minutos.

1. Instalá las librerías:
   ```
   pip install google-api-python-client google-auth-oauthlib
   ```
2. En https://console.cloud.google.com:
   - Creá un proyecto.
   - Habilitá la **Google Calendar API** y la **Google Tasks API**.
   - En "Pantalla de consentimiento OAuth", elegí tipo Externo y agregate como usuario de prueba.
   - En "Credenciales", creá un **ID de cliente OAuth** de tipo **App de escritorio**.
   - Descargá el JSON y guardalo como `credentials.json` junto a `tareas_widget.pyw`.
3. En el widget: ⚙ → Google Calendar → **Conectar / autorizar**. Se abre el navegador para aceptar los permisos.
4. Tildá "Sincronizar con Google Calendar" y guardá.

Qué hace la sincronización:
- **Qué categorías van a Google**: en ⚙, la casilla **Google** al lado de cada categoría. Las destildadas quedan solo en el widget, con sus avisos igual. Si destildás una, sus tareas se borran de Google; si la volvés a tildar, se crean de nuevo. Lo que vino de Google sigue sincronizado aunque lo muevas a una categoría destildada.
- Las tareas con fecha se crean como eventos de 30 min, con su recordatorio. Si las editás o las borrás, también se actualizan o se borran en Google.
- Si está tildado "Importar eventos", los eventos de los próximos 14 días se agregan como tareas, en la categoría que elijas. Esas tareas llevan la marca ⟳.
- Sincroniza cada 5 minutos y cada vez que cambiás algo. También desde el menú: clic derecho → "Sincronizar ahora".
- De los eventos que se repiten (semanales, etc.) se importa **solo la próxima repetición**. Cuando la marcás hecha o ya pasó, aparece la siguiente.
- **Sincroniza en las dos direcciones**: si cambiás el título o la fecha, o marcás como hecha (✔), en el widget, se cambia en Google; y si lo cambiás o lo borrás en Google, se actualiza en el widget.
- **Categoría de lo que viene de Google:**
  - Si el evento tiene **color** en Google Calendar, va a la categoría de color más parecido. Con las categorías de fábrica: **Banana → Trabajo**; Tomate / Flamenco / Mandarina / Uva → Urgente; Pavo real / Lavanda / Arándano → Personal; Salvia / Albahaca → Ideas. La lista exacta está en ⚙. Cambiarle el color en Google lo cambia de categoría en el widget.
  - Sin color (o Grafito) va a la "Categoría de importados" de ⚙. Si la cambiás, te ofrece pasar también las que ya estaban importadas.
  - La próxima repetición de un evento repetido va a la misma categoría que la anterior. Si la moviste a mano, la siguiente también va ahí.
  - Para mover cualquier tarea a otra categoría: clic derecho → **Mover a**.
- Al borrar en el widget un evento que vino de Google, te pregunta si querés borrarlo también de Google.

Los errores se anotan en `tareas_error.log`.

## Celular (Google Drive)
Para que la futura app del celular vea lo mismo, el widget puede dejar una copia en **tu** Google Drive (en una carpeta oculta de la app, no la ves entre tus archivos y la app no ve tus otros archivos).
1. En ⚙ tildá **"Sincronizar con Google Drive (para la app del celular)"** y Guardar.
2. Al Guardar te pregunta si querés dar el permiso de Drive: decí que sí, se abre Google en el navegador y ahí tildá **todas** las casillas. (También está el botón **Conectar / autorizar** justo debajo de esa casilla, al final de ⚙.)
3. Listo: cada minuto combina con lo que haya en Drive, tarea por tarea, igual que entre PCs. Lo hace la misma PC que tiene el turno de Google. Abajo de la casilla dice cuándo fue la última vez.
- Se comparten las tareas, el diario, el plan y las categorías. **La contraseña del mail no se sube nunca.**

## Usarlo en otra computadora tuya
La carpeta está en OneDrive, así que la otra PC ya la tiene. Solo falta:
1. Instalar **Python** desde https://www.python.org/downloads/. Durante la instalación, tildá **"Add python.exe to PATH"**.
2. Doble clic en **`instalar_librerias.bat`**.
3. Abrir **`tareas_widget.pyw`**. Usa las mismas tareas, ajustes y cuenta de Google.
4. En ⚙, tildar **"Iniciar con Windows"** (hay que hacerlo en cada PC).

**Se puede tener abierto en varias PCs a la vez.** Cada una vigila la carpeta y, cuando OneDrive trae cambios de la otra, los combina tarea por tarea:
- Lo que agregás, tildás, editás o borrás en una PC aparece en la otra en unos segundos (lo que tarde OneDrive en sincronizar).
- Si justo editaste la misma tarea en las dos PCs, queda la edición más reciente.
- Si OneDrive igual crea una copia en conflicto (`tareas-NOMBREPC.json`), el widget la combina sola y la borra.
- **Con Google sincroniza una sola PC a la vez** (para no duplicar eventos). Las demás muestran "GCal: lo hace NOMBREPC" y sus cambios llegan a Google a través de esa. Si esa PC se cierra o se apaga, otra toma el turno sola en unos minutos. Clic derecho → "Sincronizar Google Calendar ahora" toma el turno en el momento.
- La posición, el ancho, los temporizadores y qué listas están plegadas son de cada PC (archivo `tareas_local_NOMBREPC.json`). Los ajustes de ⚙ se comparten.

## Que otra persona lo use con su cuenta
Pasale **solo**: `tareas_widget.pyw`, `instalar_librerias.bat` y este `LEEME.md`.

**Nunca le pases estos archivos:**

| Archivo | Por qué no |
|---|---|
| `token.json` | Es **tu llave de acceso** a tu Google Calendar y Tasks: quien lo tenga puede leer y modificar tu calendario |
| `tareas_config.json` | Tiene la **contraseña de aplicación de tu mail** |
| `tareas.json` | Son tus tareas |

Para Google Calendar hay dos caminos:
- **Usar tu proyecto (más fácil):** agregás su mail como **usuario de prueba** en Google Cloud (Google Auth Platform → Público → Usuarios de prueba; entran hasta 100 personas) y le pasás también tu `credentials.json`. Ese archivo solo identifica la app, no da acceso a tu cuenta. Después la persona hace ⚙ → Conectar / autorizar con **su** cuenta.
- **Su propio proyecto:** hace los pasos de la sección "Google Calendar" con su cuenta y usa su propio `credentials.json`. Queda independiente.

## Qué es lo de Google Cloud
Google no deja que cualquier programa entre a tu calendario. Todo programa que use Calendar o Tasks tiene que estar **registrado como "app"** en Google Cloud, aunque sea tuyo y lo uses solo vos:
1. **Proyecto** ("My First Project"): la carpeta donde vive la app en Google.
2. **APIs habilitadas** (Calendar y Tasks): qué servicios de Google va a usar la app.
3. **Pantalla de consentimiento**: lo que se ve al autorizar ("Tareas Widget quiere acceder a…") y la lista de usuarios de prueba.
4. **ID de cliente OAuth → `credentials.json`**: identifica **a la app**. Le dice a Google qué programa pide acceso.
5. **Conectar / autorizar → `token.json`**: cuando aceptaste en el navegador, Google le dio al widget **un permiso para tu cuenta**. Ese permiso se guarda en `token.json`.

En resumen: `credentials.json` identifica la app y `token.json` es tu permiso. Por eso el primero se puede compartir y el segundo nunca.

Es **gratis**: no hace falta tarjeta ni facturación, y el widget queda muy lejos de los límites de uso.

Para ver o quitar el acceso del widget (o de cualquier otra app) a tu cuenta: https://myaccount.google.com/connections
