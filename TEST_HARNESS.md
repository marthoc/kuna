# Kuna API Thumbnail Tester

Simple command-line tool for testing Kuna API thumbnail requests. More sophisticated than curl, but not over-engineered.

## Installation

```bash
pip install -r test_requirements.txt
```

## Usage

```bash
python test_kuna_api.py <email> <password> <camera_serial> [options]
```

### Arguments

- `email` - Kuna account email
- `password` - Kuna account password
- `camera_serial` - Camera serial number

### Options

- `--interval N` - Seconds between requests (default: 5)
- `--count N` - Number of requests to make (default: 10)
- `--no-live` - Don't use live=1 parameter
- `--event-id ID` - Fetch specific event thumbnail

## Examples

Test with 5 second interval (likely to hit rate limits):
```bash
python test_kuna_api.py user@example.com password123 OOKNBL020271902468 --interval 5 --count 10
```

Test with 30 second interval (new default):
```bash
python test_kuna_api.py user@example.com password123 OOKNBL020271902468 --interval 30 --count 10
```

Test without live parameter:
```bash
python test_kuna_api.py user@example.com password123 OOKNBL020271902468 --no-live
```

Test specific event:
```bash
python test_kuna_api.py user@example.com password123 OOKNBL020271902468 --event-id EVENT123
```

## Output

```
Kuna API Thumbnail Tester
Camera: OOKNBL020271902468
Interval: 5s
Count: 10
Live: True
Event ID: None
============================================================

Authenticating...
✓ Authenticated

✓ [20:30:15.123] Req 1/10: 200 1234ms 45678bytes
✓ [20:30:20.456] Req 2/10: 200 1198ms 45678bytes
✗ [20:30:25.789] Req 3/10: 503 456ms 0bytes
  Error: Service Unavailable
...

============================================================
Summary: 7/10 successful (70.0%)
Avg response time: 856ms
```

## Use Cases

- Find the optimal request interval to avoid 503 errors
- Test different URL parameters (live vs non-live)
- Validate rate limiting fixes
- Test with different credentials/accounts
