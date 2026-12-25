// Source of app.js. Rebuild: npx esbuild web/client.js --bundle --minify --outfile=web/app.js
import { DiscordSDK } from "@discord/embedded-app-sdk";

const $ = (id) => document.getElementById(id);
const post = async (url, body) => {
  const reply = await fetch(url, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
  if (!reply.ok) throw new Error(reply.status);
  return reply.json();
};

async function start() {
  const { clientId } = await (await fetch("api/config")).json();
  const sdk = new DiscordSDK(clientId);
  await sdk.ready();
  const { code } = await sdk.commands.authorize({ client_id: clientId, response_type: "code", state: "", prompt: "none", scope: ["identify"] });
  const { session } = await post("api/token", { code });

  const send = async (action, cell) => {
    try {
      draw(await post("api/game", { session, room: sdk.instanceId, action, cell }));
    } catch {
      $("status").textContent = "Lost the bot. Close the activity and open it again.";
    }
  };

  const cells = Array.from({ length: 9 }, (_, i) => {
    const cell = document.createElement("button");
    cell.setAttribute("aria-label", `Square ${i + 1}`);
    cell.onclick = () => send("move", i);
    return $("board").appendChild(cell);
  });

  function draw({ seats, board, turn, winner, line, you }) {
    const full = seats.X && seats.O;
    for (const mark of ["X", "O"]) {
      const player = seats[mark];
      $(mark).textContent = player ? `${mark}  ${player.name} (${player.wins})` : `${mark}  open seat`;
      $(mark).className = full && !winner && turn === mark ? "turn" : "";
    }
    cells.forEach((cell, i) => {
      cell.textContent = board[i];
      cell.className = `${board[i]} ${line.includes(i) ? "win" : ""}`;
    });
    $("status").textContent = !full ? "Waiting for two players"
      : winner === "draw" ? "Draw"
      : winner ? `${seats[winner].name} wins`
      : you === turn ? "Your turn"
      : `${seats[turn].name}'s turn`;
    const action = !you && !full ? "join" : you && winner ? "rematch" : null;
    $("action").hidden = !action;
    $("action").textContent = action === "join" ? "Take a seat" : "Play again";
    $("action").onclick = () => send(action);
  }

  const poll = async () => { await send("state"); setTimeout(poll, 1000); };
  poll();
}

start().catch((error) => { console.error(error); $("status").textContent = "Couldn't connect. Check the bot's terminal."; });
