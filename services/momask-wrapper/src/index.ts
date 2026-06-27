import { getConfig } from "./config.js";
import { createMomaskClient } from "./momaskClient.js";
import { convertBvhToVrma } from "./converter/bvhToVrma.js";
import { createAppServer } from "./server.js";

const config = getConfig();
const momaskClient = createMomaskClient(config.momaskApiBaseUrl, config.momaskTimeoutMs);
const server = createAppServer({ config, momaskClient, converter: convertBvhToVrma });

server.listen(config.port, config.host, () => {
  console.log(`event=server_start host=${config.host} port=${config.port}`);
});

process.on("SIGTERM", () => {
  server.close(() => process.exit(0));
});

process.on("SIGINT", () => {
  server.close(() => process.exit(0));
});
