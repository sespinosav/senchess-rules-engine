# Cómo iniciar y controlar una partida

[Tablero](https://engine.senchess.io) · [Nueve intercambios completos](examples.json) · [Contrato técnico](contract.md) · [Esquema JSON](protocol.schema.json)

**El motor arbitra. Cada jugada la elige y la envía el consumidor.** El núcleo recibe la posición, el historial y la jugada propuesta. No necesita saber si quien la envió es una persona, una aplicación o un programa externo. Que una jugada aparezca en legal_moves solo significa que está permitida. No hay orden de preferencia.

## Desde el tablero

1. Al abrir la página por primera vez tienes un tablero clásico sin reloj. Puedes mover ambos colores. Al recargar la misma pestaña se recupera la partida activa.
2. Para armar una posición abre **Position / FEN**. Usa **Clear** para vaciar el tablero. Elige una pieza y pulsa la casilla donde debe ir. Coloca un rey de cada color. Con **Eraser** puedes quitar piezas. Elige quién mueve en **Side to move** y revisa **Castling rights**. También puedes pegar directamente un FEN de seis campos.
3. Para jugar sin tiempo, deja **Free play · untimed**. Para configurar un reloj elige **Choose opponent & clock…** en **Start as**. Pulsa **Load position**. Si elegiste configurar la partida, selecciona el reloj y pulsa **Start game**.
4. Abre **API** para ver qué se envió y qué contestó el árbitro. Hazlo al crear la partida y de nuevo después de mover. Las credenciales están ocultas.

La posición se valida antes de sustituir tu partida. Si el servidor la rechaza, corrige el tablero y vuelve a intentar. Si ya estás en una partida con otra persona, iniciar una nueva abandona la anterior.

## Qué significa cada campo

| Campo | Cómo leerlo |
|---|---|
| protocol | El número 1 identifica la versión del formato JSON. Funciona igual por HTTP y WebSocket. |
| type | La operación. game.create abre una sala y move.submit intenta una jugada. Si omites type, solo calculas una posición. |
| initial_fen | Posición inicial de la sala. Omítelo para usar la salida clásica. |
| moves | Historial en orden, solo para cálculos sin sala. La sala ya guarda las jugadas aceptadas. |
| uci | Una jugada en coordenadas. e2e4 va de e2 a e4, e1g1 es el enroque corto blanco y a7a8q corona en dama. |
| ply | Jugadas individuales ya aceptadas. Empieza en 0 aunque el FEN indique que empiezan las negras. |
| san | Notación que devuelve el árbitro para mostrar al jugador. Nf7+ es caballo a f7 con jaque. |
| clock | null significa sin límite. Si hay reloj, indica saldos al empezar el turno, lado activo y referencia de tiempo del servidor. |

## Crear una sala clásica sin reloj

Envía JSON con Content-Type application/json a **POST https://engine.senchess.io/v1/play**.

```json
{"protocol":1,"type":"game.create","mode":"free_play"}
```

Recibes `game.created`. Guarda `game.game_id`, `actor_id` y `token`. Esta es una selección de los campos de la respuesta.

```json
{
  "type":"game.created",
  "game":{
    "status":"IN_PROGRESS",
    "clock":null,
    "board":{"turn":"w","ply":0,"in_check":false,"checked_king_square":null}
  }
}
```

Para jugar el primer movimiento, reemplaza los tres valores entre ángulos por los que recibiste. El token solo lo debe conocer quien controla ese asiento.

```json
{
  "protocol":1,
  "type":"move.submit",
  "game_id":"<game.game_id>",
  "actor_id":"<actor_id>",
  "token":"<token>",
  "ply":0,
  "uci":"e2e4"
}
```

La respuesta `move.accepted` incluye `san: "e4"`, `ply: 1`, el FEN actualizado y las respuestas legales de las negras en `legal_moves`. Si la jugada termina la partida llega `game.ended`. Si pierdes la conexión, envía `sync.request` con los mismos tres identificadores y sin ply ni uci. Verifica el resultado antes de reenviar una jugada.

## Empezar desde una posición con cinco minutos y dos segundos de incremento

```json
{
  "protocol":1,
  "type":"game.create",
  "mode":"free_play",
  "initial_fen":"r1bq3k/pp4pp/8/3pN3/3P4/8/PP3PPP/R2Q2K1 w - - 0 1",
  "time_control":{
    "type":"fischer",
    "white_config":{"initial_ms":300000,"increment_ms":2000}
  }
}
```

El FEN describe las ocho filas, quién juega, los enroques disponibles, la captura al paso, el contador de medias jugadas y el número de movimiento. En esta posición prueba `e5f7`. El árbitro devuelve `Nf7+`, `in_check: true` y `checked_king_square: "h8"`.

Cada lado empieza con 300 000 ms. Si el árbitro recibe la primera jugada legal tras cuatro segundos, a las blancas les quedan 298 000 ms. El reloj pasa a las negras. Si quieres darles otro tiempo, añade por ejemplo `"black_config":{"initial_ms":180000,"increment_ms":2000}` dentro de time_control. En pantalla introduces segundos. La API recibe milisegundos, salvo los días por jugada de correspondencia.

Dispones de tiempo ilimitado, tiempo fijo, Fischer, Bronstein, demora simple, byoyomi, etapas y correspondencia. El servidor mide el tiempo. Una jugada recibida justo al vencer el plazo llega tarde.

## Qué ocurre si el tablero es inválido

```json
{"protocol":1,"type":"game.create","initial_fen":"8/8/8/8/8/8/8/8 w - - 0 1"}
```

Faltan ambos reyes. La respuesta HTTP es **422**. El instante de servidor varía en cada intento.

```json
{"type":"error","code":"INVALID_INITIAL_FEN","game_id":null,"sync_fen":null,"ply":null,"in_check":null,"checked_king_square":null,"clock":null,"server_time":1797790000000}
```

No se abre una sala ni empieza un reloj. También se rechazan posiciones ya terminadas al crear una partida. Para inspeccionarlas, usa el cálculo sin sala con `fen`.

## Calcular sin guardar una partida

```json
{"protocol":1,"moves":["e2e4","e7e5"],"uci":"g1f3"}
```

Se reconstruyen e4 y e5 y se intenta Cf3. En la respuesta verás `san: ["e4","e5","Nf3"]`, porque la notación de la API está en inglés. No incluyas g1f3 a la vez en moves y en uci. Para obtener únicamente la posición inicial basta con `{"protocol":1}`.
