# API comparison: 1.4.0 to 1.5.0

Verdict: too small. These changes need a major bump; 1.4.0 to 1.5.0 is too small.

## Breaking changes

- pkg.client.Client.fetch: parameter 'timeout' default changed from 30 to 10
- pkg.client.Client.fetch: parameter 'retries' became keyword-only
- pkg.client.connect: parameter 'secure' default changed from False to True

## Compatible changes

- pkg.client.connect: new optional parameter 'token'
- pkg.client.ping: added
