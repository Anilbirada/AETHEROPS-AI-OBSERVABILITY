/**
 * Lightweight AetherOps JavaScript / Node.js SDK
 */
export class AetherOpsClient {
  constructor({
    apiKey,
    endpoint = "http://localhost:8090",
    service = "ai-app",
    environment = "production",
    useGateway = true,
  }) {
    this.apiKey = apiKey;
    this.endpoint = endpoint.replace(/\/$/, "");
    this.service = service;
    this.environment = environment;
    this.useGateway = useGateway;
    this.buffer = [];
  }

  async track(event, { buffer = false } = {}) {
    const payload = {
      service: this.service,
      environment: this.environment,
      kind: "llm",
      status: "ok",
      idempotency_key: crypto.randomUUID(),
      trace_id: event.trace_id || crypto.randomUUID().slice(0, 16),
      span_id: event.span_id || crypto.randomUUID().slice(0, 16),
      ...event,
    };
    if (buffer) {
      this.buffer.push(payload);
      return { buffered: true, count: this.buffer.length };
    }
    const path = this.useGateway ? "/v1/telemetry" : "/api/v1/events";
    const res = await fetch(`${this.endpoint}${path}`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        "X-API-Key": this.apiKey,
      },
      body: JSON.stringify(payload),
    });
    if (!res.ok) throw new Error(`AetherOps ingest failed: ${res.status}`);
    return res.json();
  }

  async flush() {
    if (!this.buffer.length) return { accepted: 0 };
    const events = this.buffer.splice(0, this.buffer.length);
    const path = this.useGateway ? "/v1/telemetry/batch" : "/api/v1/events/batch";
    const res = await fetch(`${this.endpoint}${path}`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        "X-API-Key": this.apiKey,
      },
      body: JSON.stringify({ events }),
    });
    if (!res.ok) throw new Error(`AetherOps batch ingest failed: ${res.status}`);
    return res.json();
  }
}
