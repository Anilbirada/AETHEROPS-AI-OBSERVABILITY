# AetherOps Telemetry SDKs

## Python Example (OpenAI / Anthropic / Gemini / RAG)
```python
from aetherops_sdk import AetherOpsClient

client = AetherOpsClient(
    api_key="aeth_your_workspace_key",
    endpoint="http://localhost:8000",
    service="support-copilot",
    use_gateway=False,  # Set True when routing via Go gateway on :8090
)

with client.span("answer_customer", model="gpt-4o-mini", provider="openai", prompt="Where is my order?") as sp:
    # Call OpenAI / Gemini / Anthropic here
    sp["completion"] = "Your order is out for delivery."
    sp["input_tokens"] = 120
    sp["output_tokens"] = 42
    sp["cost_usd"] = 0.00018
```

## JavaScript / Node.js Example
```js
import { AetherOpsClient } from "./aetherops.mjs";

const aether = new AetherOpsClient({
  apiKey: "aeth_your_workspace_key",
  endpoint: "http://localhost:8000",
  service: "checkout-agent",
  useGateway: false,
});

await aether.track({
  name: "summarize_cart",
  model: "claude-3.5-sonnet",
  provider: "anthropic",
  latency_ms: 620,
  input_tokens: 340,
  output_tokens: 95,
  cost_usd: 0.0024,
});
```
