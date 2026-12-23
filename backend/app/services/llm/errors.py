"""One error type for every AI provider, with a message that is safe to show a user.

`kind` lets the UI and the pipeline react without parsing text:
  disabled       AI is switched off on this server
  unsafe_url     the configured address is not allowed
  unreachable    the AI server could not be reached
  model_missing  the chosen model is not installed / not available to this key
  not_vision     the chosen review model cannot read images
  auth_failed    the provider rejected the API key
  not_connected  a cloud provider is selected but no key is connected in this session
  rate_limited   the provider is throttling the account or it is out of credit
  timeout        the provider took too long
  refused        the provider's safety system declined the request
  bad_output     the model answered, but not with usable JSON
  provider_error anything else the provider reported

Messages never contain API keys: they are built from our own text plus, at most,
the provider's error message after `scrub()` has removed the key.
"""

from __future__ import annotations

SETTINGS_KINDS = {"unsafe_url", "unreachable", "model_missing", "not_vision", "auth_failed", "not_connected"}


class AIError(RuntimeError):
    def __init__(self, message: str, kind: str = "provider_error"):
        super().__init__(message)
        self.kind = kind

    @property
    def fix_in_settings(self) -> bool:
        """True when the user can fix this themselves on the Settings page."""
        return self.kind in SETTINGS_KINDS


def scrub(text: str, *secrets: str | None) -> str:
    """Remove secrets from text that came back from a provider before logging or showing it."""
    for secret in secrets:
        if secret and len(secret) >= 4:
            text = text.replace(secret, "[redacted]")
    return text
