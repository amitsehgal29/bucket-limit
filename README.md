# bucket-limit

Simulate a token-bucket rate limiter over request timestamps.

The bucket starts full. Tokens refill at `--rate` tokens per second, up
to `--capacity`. Each request costs one token and is allowed when at
least one token is available; otherwise it is rejected. Requests are
processed in timestamp order, and requests with the same timestamp keep
their input order. The result table is printed in the original input
order. A JSON summary is printed to stderr. The process exits 1 when
any request is rejected.

Standard library only. Requires Python 3. Timestamps are naive
wall-clock values.

## How to run

Simulate a bucket of 3 tokens that refills at 1 token per second:

```bash
python3 bucket_limit.py samples/requests.csv --capacity 3 --rate 1
```

Run the tests:

```bash
python3 -m unittest -v
```

## Example output

From a real run of

`python3 bucket_limit.py samples/requests.csv --capacity 3 --rate 1`.

The JSON summary is written to stderr; the decision table is written to
stdout. The exit code is 1 because 2 of the 10 requests are rejected:
`req-04` arrives in the opening burst after the bucket is empty, and
`req-06` arrives one second later before a full token has refilled.

```
{
  "requests": "samples/requests.csv",
  "count": 10,
  "capacity": 3.0,
  "rate": 1.0,
  "allowed": 8,
  "rejected": 2,
  "ok": false
}
timestamp            request_id  tokens_left  decision
2026-12-18 09:00:00  req-01      2            allow   
2026-12-18 09:00:00  req-02      1            allow   
2026-12-18 09:00:00  req-03      0            allow   
2026-12-18 09:00:00  req-04      0            reject  
2026-12-18 09:00:01  req-05      0            allow   
2026-12-18 09:00:01  req-06      0            reject  
2026-12-18 09:00:02  req-07      0            allow   
2026-12-18 09:00:05  req-08      2            allow   
2026-12-18 09:00:05  req-09      1            allow   
2026-12-18 09:00:10  req-10      2            allow   
```
