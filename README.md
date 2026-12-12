# COLA Cloud Python SDK

Official Python SDK for the [COLA Cloud API](https://colacloud.us) - Access the TTB COLA Registry of alcohol product label approvals.

COLA Cloud is an independent service that turns public TTB label approvals into searchable, enriched data. An approval record is not a unique product or proof of current retail availability. See the [product-data workflow and source limits](https://colacloud.us/product-enrichment) and [California wine recipe](https://colacloud.us/data/california-wine).

## Installation

```bash
pip install colacloud
```

Or with `uv`:

```bash
uv add colacloud
```

## Quick Start

```python
from colacloud import ColaCloud

# Initialize the client
client = ColaCloud(api_key="your-api-key")

# One page of California-origin wine approvals in a fixed date scope
colas = client.colas.list(
    product_type="wine",
    origin="California",
    approval_date_from="2026-08-01",
    approval_date_to="2026-08-31",
    per_page=1,
)
print(f"Returned {len(colas.data)} records on this page")
for cola in colas.data:
    print(f"{cola.brand_name}: {cola.product_name}")

# Retrieve a real ID returned by search; an empty page is valid
if colas.data:
    cola = client.colas.get(colas.data[0].ttb_id)
    print(f"ABV: {cola.abv}%")  # May be None
    print(f"Images: {len(cola.images)}")

# Don't forget to close when done
client.close()
```

## Features

- **Sync and Async Clients**: Use `ColaCloud` for synchronous code or `AsyncColaCloud` for async/await
- **Type Hints**: Full type annotations with Pydantic models
- **Automatic Pagination**: Iterate through large result sets effortlessly
- **Quota Tracking**: Access usage quotas for detail views and list records
- **Custom Exceptions**: Specific exceptions for different error types

## Synchronous Client

```python
from colacloud import ColaCloud

# Using context manager (recommended)
with ColaCloud(api_key="your-api-key") as client:
    # Search COLAs
    response = client.colas.list(
        q="cabernet",
        product_type="wine",
        origin="California",
        abv_min=12.0,
        abv_max=15.0,
        page=1,
        per_page=50,
    )

    print(f"Returned {len(response.data)} records on this page")
    for cola in response.data:
        print(f"- {cola.brand_name}: {cola.product_name}")

# Or manage lifecycle manually
client = ColaCloud(api_key="your-api-key")
try:
    colas = client.colas.list(q="bourbon")
finally:
    client.close()
```

## Asynchronous Client

```python
import asyncio
from colacloud import AsyncColaCloud


async def main():
    async with AsyncColaCloud(api_key="your-api-key") as client:
        # Search COLAs
        response = await client.colas.list(q="bourbon")

        # Async iteration
        async for cola in client.colas.iterate(q="whiskey", cursor="", per_page=5, max_pages=2):
            print(cola.ttb_id)


asyncio.run(main())
```

## API Reference

### COLAs

#### List/Search COLAs

The example below lists filter options. Filters combine, so using every option at once can produce an empty result. Use `origin` for a recorded state or country name and `domestic_or_imported` for the broader distinction.

```python
response = client.colas.list(
    q="search query",  # Brand, product, permit, applicant/company, etc.
    product_type="wine",  # malt beverage, wine, distilled spirits
    category="Wine",  # Beer, Wine, Liquor
    derived_subcategory="Wine > Red Wine",
    origin="France",  # Country or state
    brand_name="Chateau",  # Partial match
    permit_number="CA-I-12345",
    barcode_value="012345678905",
    approval_date_from="2024-01-01",
    approval_date_to="2024-12-31",
    abv_min=10.0,
    abv_max=20.0,
    volume_unit="milliliters",  # Required with volume_min/volume_max
    volume_min=375,
    volume_max=750,
    container_type="bottle,can",
    sort="approval_date_desc",  # Default, newest approvals first
    page=1,
    per_page=20,  # Max 100
)

# Access results
for cola in response.data:
    print(cola.ttb_id, cola.brand_name)

# Pagination info
print(f"Returned {len(response.data)} records")
if response.pagination.total is not None:
    print(f"Total results: {response.pagination.total}")
print(f"More pages available: {response.pagination.has_more}")
```

#### Get Single COLA

```python
matches = client.colas.list(product_type="wine", origin="California", per_page=1)
if not matches.data:
    raise SystemExit("No matches in the query scope")
cola = client.colas.get(matches.data[0].ttb_id)

# Basic info
print(cola.ttb_id)
print(cola.brand_name)
print(cola.product_name)
print(cola.product_type)
print(cola.abv)

# A single filing can credit multiple parties for the same activity.
for row in cola.production_activities:
    print(row.activity, row.company_name, row.city, row.state, row.permit_number)

# Images
for image in cola.images:
    print(f"{image.container_position}: {image.image_url}")

# Barcodes
for barcode in cola.barcodes:
    print(f"{barcode.barcode_type}: {barcode.barcode_value}")

# LLM-enriched data
print(cola.llm_product_description)
print(cola.llm_category_path)
print(cola.llm_tasting_note_flavors)
```

Both sync and async detail calls return a list of `ColaProductionActivity` objects.
An empty list means no rows are available. A row may identify only a state or
only a company. Its permit belongs to the credited activity and can differ from
the filing permit. A bottler's address may be its business address.
See the [production activity definitions](https://docs.colacloud.us/data-products/snowflake#cola_production_activities).

#### Search history and pagination

One result represents one filing. Ordinary searches without dates start 365 days ago.
An exact 14-digit TTB ID in `q` or a status of `expired`, `surrendered` or `revoked`
searches all available years. An explicit approval-date bound takes precedence, is
inclusive and excludes undated filings. For dated history use `approval_date_from="2005-01-01"`.
Inspect `response.defaults_applied` for the automatic date and `response.search_mode`
for a special match such as `ttb_id`.

Numbered pages run from 1 through 100. For longer results, keep the default sort,
send `cursor=""` to start, then pass `response.pagination.next_cursor` unchanged
with the same filters and page size. Stop when `has_more` is false. A missing
total means the count is unknown. Each returned row uses one list record.

```python
# Both sync and async iterators accept cursor and max_pages.
# This loop reads at most two pages of five rows each.
for filing in client.colas.iterate(
    brand_name="Ceria",
    product_type="malt beverage",
    approval_date_from="2021-03-01",
    approval_date_to="2021-03-31",
    cursor="",
    per_page=5,
    max_pages=2,
):
    print(filing.ttb_id, filing.application_status, filing.domestic_or_imported)
```

Use `.list()` for one page or to save a continuation for later. Both pagination
modes also work on `client.permittees`. See the
[registry reference](https://docs.colacloud.us/registry-reference) for examples.

### Permittees

#### List/Search Permittees

```python
response = client.permittees.list(
    q="distillery",  # Search by company name
    state="CA",  # Two-letter state code
    is_active=True,  # Active permit status
    sort="relevance_desc",
    page=1,
    per_page=20,
)

for permittee in response.data:
    print(f"{permittee.company_name}: {permittee.colas} COLAs")
```

#### Get Single Permittee

```python
matches = client.permittees.list(state="CA", per_page=1)
if not matches.data:
    raise SystemExit("No permittees found")
permittee = client.permittees.get(matches.data[0].permit_number)

print(permittee.company_name)
print(permittee.company_state)
print(permittee.colas)  # Total COLAs
print(permittee.is_active)

# Recent COLAs from this permittee
for cola in permittee.recent_colas:
    print(f"- {cola.brand_name}")
```

#### Iterate All Permittees

```python
for permittee in client.permittees.iterate(state="NY"):
    print(f"{permittee.permit_number}: {permittee.company_name}")
```

### Barcode Lookup

Barcode lookup returns matching approval records from decoded label images. Codes may be missing or repeated across approvals; review the candidate records before treating a match as a product identity. The UPC example uses a code from the [existing whiskey evaluation sample](https://colacloud.us/data-packs/whiskey).

```python
result = client.barcode.lookup("869357000220")

print(f"Barcode: {result.barcode_value}")
print(f"Type: {result.barcode_type}")
print(f"Found {result.total_colas} COLAs")

for cola in result.colas:
    print(f"- {cola.brand_name}")
```

### API Usage

```python
usage = client.get_usage()

print(f"Tier: {usage.tier}")
print(f"Period: {usage.current_period}")
print(f"Detail views: {usage.detail_views.used} / {usage.detail_views.limit}")
print(f"List records: {usage.list_records.used} / {usage.list_records.limit}")
print(f"Burst limit: {usage.per_minute_limit} req/min")
```

## Error Handling

```python
from colacloud import (
    ColaCloud,
    ColaCloudError,
    AuthenticationError,
    RateLimitError,
    NotFoundError,
    ValidationError,
    ServerError,
)

client = ColaCloud(api_key="your-api-key")

ttb_id = input("TTB ID returned by search: ").strip()
try:
    # Replace with an ID returned by your search
    cola = client.colas.get(ttb_id)
except AuthenticationError:
    print("Invalid API key")
except NotFoundError:
    print("COLA not found")
except RateLimitError as e:
    print(f"Rate limit exceeded. Retry after {e.retry_after} seconds")
except ValidationError as e:
    print(f"Invalid request: {e.message}")
except ServerError:
    print("Server error, try again later")
except ColaCloudError as e:
    print(f"API error: {e}")
```

## Configuration

```python
from colacloud import ColaCloud

# Custom configuration
client = ColaCloud(
    api_key="your-api-key",
    base_url="https://custom.api.com/v1",  # For testing
    timeout=60.0,  # Request timeout in seconds
)

# Or bring your own HTTP client
import httpx

custom_client = httpx.Client(
    timeout=httpx.Timeout(60.0),
    limits=httpx.Limits(max_connections=10),
)

client = ColaCloud(
    api_key="your-api-key",
    http_client=custom_client,
)
```

## Models

All responses are fully typed with Pydantic models:

- `ColaSummary` - Summary COLA info (list responses)
- `ColaDetail` - Full COLA info with images and barcodes
- `ColaImage` - Image metadata
- `ColaBarcode` - Barcode data
- `PermitteeSummary` - Summary permittee info
- `PermitteeDetail` - Full permittee info with recent COLAs
- `BarcodeLookupResult` - Barcode lookup results
- `UsageInfo` - API usage statistics
- `Pagination` - Pagination metadata
- `RateLimitInfo` - Rate limit information

## Development

```bash
# Clone the repository
git clone https://github.com/cola-cloud-us/colacloud-python.git
cd colacloud-python

# Install dependencies with uv
uv sync --dev

# Run tests
uv run pytest

# Run tests with coverage
uv run pytest --cov=src/colacloud

# Format code
uv run ruff format .
uv run ruff check --fix .

# Type checking
uv run mypy src/colacloud
```

## License

MIT License covers this SDK; see [LICENSE](LICENSE). Data and label artwork have separate rights and terms.

## Links

- [COLA Cloud Website](https://colacloud.us)
- [API Documentation](https://docs.colacloud.us/api-reference)
- [GitHub Repository](https://github.com/cola-cloud-us/colacloud-python)

Public support: help@colacloud.us

### Applicant trade names

COLA list and detail models expose `applicant_trade_name`: the applicant DBA/trade
name explicitly marked “Used on label” in the captured TTB form. It is separate
from the product brand and legal company. `None` means no unambiguous marked
value was captured, not proof that the applicant has no trade name.
Use the existing permit-number and approval-date filters to select a cohort.

## Certificate trust security update

This release requires `certifi>=2026.10.19` to remove trust paths affected by the
October 2026 eMudhra CA compromise. Upgrade this package and `certifi` in existing
environments. Explicit custom CA bundles remain the caller's responsibility.
