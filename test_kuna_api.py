#!/usr/bin/env python3
"""
Simple Kuna API thumbnail tester.
Usage: python test_kuna_api.py <email> <password> <camera_serial> [options]

Examples:
  python test_kuna_api.py user@example.com password123 SN123456 --interval 5 --count 10
  python test_kuna_api.py user@example.com password123 SN123456 --no-live
  python test_kuna_api.py user@example.com password123 SN123456 --event-id EVENT123
"""
import asyncio
import aiohttp
import argparse
from datetime import datetime
import sys


async def get_token(session, email, password):
    """Authenticate and get API token."""
    url = "https://server.kunasystems.com/api/v1/login"
    payload = {"email": email, "password": password}

    async with session.post(url, json=payload) as response:
        if response.status == 200:
            data = await response.json()
            return data.get('token')
        else:
            error = await response.text()
            raise Exception(f"Auth failed: {response.status} - {error}")


async def check_api_status(session):
    """Check if the Kuna API itself is healthy."""
    status_url = "https://server.kunasystems.com/api/v1/status/"

    try:
        async with session.get(status_url) as response:
            if response.status == 200:
                data = await response.json()
                detail = data.get("detail", "Unknown")
                return detail == "API is OK.", detail
            else:
                return False, f"Status endpoint returned {response.status}"
    except Exception as e:
        return False, str(e)


async def test_thumbnail(session, token, camera_serial, live=True, event_id=None):
    """Fetch a single thumbnail and return status info."""
    if event_id:
        url = f"https://server.kunasystems.com/api/v1/cameras/{camera_serial}/thumbnail/{event_id}/"
    else:
        # Fixed: no double slash when no event ID
        url = f"https://server.kunasystems.com/api/v1/cameras/{camera_serial}/thumbnail/"

    params = {"live": "1"} if live else {}
    headers = {"Authorization": f"Bearer {token}"}

    start = datetime.now()
    try:
        async with session.get(url, headers=headers, params=params) as response:
            end = datetime.now()
            duration = (end - start).total_seconds()
            data = await response.read() if response.status == 200 else await response.text()

            result = {
                "status": response.status,
                "duration_ms": round(duration * 1000, 2),
                "size_bytes": len(data) if response.status == 200 else 0,
                "error": str(data)[:100] if response.status != 200 else None,
                "timestamp": datetime.now().strftime("%H:%M:%S.%f")[:-3]
            }

            # Check API status on 500-level errors
            if response.status >= 500:
                api_ok, status_detail = await check_api_status(session)
                result["api_status_ok"] = api_ok
                result["api_status_detail"] = status_detail

            return result
    except Exception as e:
        end = datetime.now()
        duration = (end - start).total_seconds()
        return {
            "status": "ERROR",
            "duration_ms": round(duration * 1000, 2),
            "size_bytes": 0,
            "error": str(e),
            "timestamp": datetime.now().strftime("%H:%M:%S.%f")[:-3]
        }


async def main():
    parser = argparse.ArgumentParser(
        description="Test Kuna API thumbnail requests",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Test with 5 second interval, 10 requests
  python test_kuna_api.py user@example.com pass123 SN123456 --interval 5 --count 10

  # Test without live parameter
  python test_kuna_api.py user@example.com pass123 SN123456 --no-live

  # Test specific event
  python test_kuna_api.py user@example.com pass123 SN123456 --event-id EVENT123
        """
    )

    parser.add_argument("email", help="Kuna account email")
    parser.add_argument("password", help="Kuna account password")
    parser.add_argument("camera_serial", help="Camera serial number")
    parser.add_argument("--interval", type=int, default=5,
                        help="Seconds between requests (default: 5)")
    parser.add_argument("--count", type=int, default=10,
                        help="Number of requests to make (default: 10)")
    parser.add_argument("--no-live", action="store_true",
                        help="Don't use live=1 parameter")
    parser.add_argument("--event-id", help="Specific event ID to fetch")

    args = parser.parse_args()

    print(f"Kuna API Thumbnail Tester")
    print(f"Camera: {args.camera_serial}")
    print(f"Interval: {args.interval}s")
    print(f"Count: {args.count}")
    print(f"Live: {not args.no_live}")
    print(f"Event ID: {args.event_id or 'None'}")
    print(f"{'='*60}\n")

    async with aiohttp.ClientSession() as session:
        # Authenticate
        print("Authenticating...")
        try:
            token = await get_token(session, args.email, args.password)
            print(f"✓ Authenticated\n")
        except Exception as e:
            print(f"✗ {e}")
            sys.exit(1)

        # Run tests
        results = []
        for i in range(args.count):
            result = await test_thumbnail(
                session, token, args.camera_serial,
                live=not args.no_live, event_id=args.event_id
            )
            results.append(result)

            # Print result
            status_icon = "✓" if result["status"] == 200 else "✗"
            status_str = f"{result['status']}" if isinstance(result['status'], int) else "ERR"
            print(f"{status_icon} [{result['timestamp']}] Req {i+1}/{args.count}: "
                  f"{status_str} {result['duration_ms']}ms {result['size_bytes']}bytes")

            if result["error"]:
                print(f"  Error: {result['error']}")

            # Show API status if checked
            if "api_status_ok" in result:
                if result["api_status_ok"]:
                    print(f"  API Status: ✓ {result['api_status_detail']}")
                else:
                    print(f"  API Status: ✗ {result['api_status_detail']}")

            # Wait before next request
            if i < args.count - 1:
                await asyncio.sleep(args.interval)

        # Summary
        success = sum(1 for r in results if r["status"] == 200)
        print(f"\n{'='*60}")
        print(f"Summary: {success}/{args.count} successful ({success/args.count*100:.1f}%)")
        avg_time = sum(r["duration_ms"] for r in results) / len(results)
        print(f"Avg response time: {avg_time:.0f}ms")


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\n\nInterrupted")
        sys.exit(0)
