# Data handling and deletion

Fictional demo documentation. Version: 2026-10-14.
Status: current

## Fictional product data handling

Fern's fictional documentation describes encrypted transport and encrypted storage. It does not specify a storage region, a HIPAA agreement, SOC 2 certification, or encryption algorithms. Those claims cannot be verified from this corpus. Never treat these demo fixtures as a real company's privacy policy.

## Workspace deletion

Only owners can request workspace deletion. A deletion request has a 7-day recovery window; after that, active data is deleted. Backups expire within 30 days after active deletion. Cancellation is a separate workflow with its own read-only period. The assistant cannot delete or recover a workspace.

## Assistant privacy

In local mock mode, chats and vectors stay on the local computer. Live DeepSeek or OpenAI mode sends the current question, bounded conversation history, and retrieved excerpts to the selected API provider. Do not enter personal data or secrets. This portfolio demo has no authentication and should run on loopback only.
