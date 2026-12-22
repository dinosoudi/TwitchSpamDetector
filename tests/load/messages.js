import exec from "k6/execution";
import http from "k6/http";
import { Counter } from "k6/metrics";

const accepted = new Counter("accepted");
const duplicates = new Counter("duplicates");
const rejected = new Counter("rejected");

export const options = {
  scenarios: {
    messages: {
      executor: "constant-arrival-rate",
      rate: Number(__ENV.RATE),
      timeUnit: "1m",
      duration: __ENV.SECONDS + "s",
      preAllocatedVUs: 12,
      maxVUs: 32,
      gracefulStop: "10s",
    },
  },
};

const samples = [
  "¡Bien jugado! El equipo aguantó hasta el final.",
  "Te rifaste con esa jugada, gracias por explicar.",
  "Pásense al canal de Sol, hacemos torneo en directo.",
  "Miren el calendario en https://calendario.example/partidas",
  "No sirves para nada, sal de la partida.",
  "¿Alguien sabe cuándo vuelve el torneo?",
  "Otra vez perdí por un segundo, qué coraje.",
  "Entremos al directo de Leo, síganlo aquí https://www.twitch.tv/leo",
  "Eres un imbécil, mejor vengan a verme a mi stream.",
  "Ayer renové mi suscripción, gracias por los emotes.",
  "¡Vamos por el récord!", "¡Vamos por el récord!",
  "¡Vamos por el récord!", "¡Vamos por el récord!",
];

export default function () {
  const index = exec.scenario.iterationInTest;
  const slot = index % samples.length;
  const user = slot < 10 ? index : index - slot + 10;
  const payload = {
    message_id: String(index),
    twitch_user_id: String(user),
    username: "viewer_" + user,
    message_content: samples[slot],
  };
  const response = http.post(__ENV.TARGET, JSON.stringify(payload), {
    headers: {
      "Content-Type": "application/json",
      "X-CSRF-Token": __ENV.CSRF,
      Origin: __ENV.ORIGIN_URL,
      Cookie: "tsd_session=" + __ENV.SESSION_COOKIE,
    },
    redirects: 0,
  });
  if (response.status !== 202) rejected.add(1);
  else if (response.json("status") === "QUEUED") accepted.add(1);
  else duplicates.add(1);
}

export function handleSummary(data) {
  const counts = {};
  for (const key of ["iterations", "accepted", "duplicates", "rejected", "dropped_iterations"]) {
    counts[key] = data.metrics[key]?.values.count ?? 0;
  }
  return { stdout: JSON.stringify(counts) };
}
