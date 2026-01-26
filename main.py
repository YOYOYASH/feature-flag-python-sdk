from package.client import FeatureFlagClient
import asyncio
import time

async def main():
    api_key = "0297befbe99387e15ee13d8755f8e05d6da6f5ea6272536a127896014e8a38a1"
    service_url = "http://127.0.0.1:8081/v1"
    client = FeatureFlagClient(api_key, service_url)
    await client.bootstrap()
    await client.start()
    user_details = {"name": "Yash", "id": "9773681926"}
    while True:
        print(client.is_enabled("new_dashboard", user_details))
        await asyncio.sleep(2)

if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass




 