"""Azure credentials for Foundry and Speech.

In Azure Container Apps the app uses its managed identity (no keys). On the
developer's Mac it uses the Azure CLI login (`az login`).
"""

from __future__ import annotations

import os

from azure.identity import AzureCliCredential, ManagedIdentityCredential


def azure_credential():
    """Return a credential to use as a context manager."""
    # Container Apps sets IDENTITY_ENDPOINT when a managed identity is enabled.
    if os.getenv("IDENTITY_ENDPOINT"):
        return ManagedIdentityCredential()
    return AzureCliCredential()
