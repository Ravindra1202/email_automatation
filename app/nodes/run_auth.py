from google_auth_oauthlib.flow import InstalledAppFlow
from pathlib import Path

SCOPES = ["https://www.googleapis.com/auth/calendar"]

flow = InstalledAppFlow.from_client_secrets_file(
    Path("./client_secret.json"), SCOPES
)
creds = flow.run_local_server(port=0)

print(creds)
# Save token
with open("token.json", "w") as f:
    f.write(creds.to_json())

print("✅ token.json saved!")
print("Access Token :", creds.token)
print("Refresh Token:", creds.refresh_token)