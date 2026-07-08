import base64

# Simple Example: Encoding a string to Base64
message = "fw_Sqf6qtMmyppgQzZHbRru2q"
encoded = base64.b64encode(message.encode('utf-8'))
print(encoded)