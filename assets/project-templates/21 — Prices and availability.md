<!-- research-purchase:id=prices -->
<!-- research-purchase:audience=agent -->
# {{PROJECT_NAME}} — prices and availability

For cross-border candidates, state tax/duty uncertainty once. Do not invent a rate, threshold, or calculated amount without a current authoritative source.

<!-- research-purchase:section=current-prices -->
| Model/SKU | Offer ID | Seller | Market | Price | Currency | Shipping | Tax/duty | Delivered cost | Stock | Returns | Checked |
|---|---|---|---|---:|---|---:|---:|---:|---|---|---|

<!-- research-purchase:section=availability-checks -->
## Availability checks

| Model/SKU | Channel ID | Channel type | URL/source | Relevant | Access status | Offer status | Checked | User help | Relevance evidence |
|---|---|---|---|---|---|---|---|---|---|

Channel types: `manufacturer-shop`, `authorized-dealer`, `retailer`, `marketplace`, `price-comparison`, `used-market`, `other`. Access: `accessible`, `403`, `channel-not-enumerable`, `blocked-other`. Offer: `in-stock`, `to-order`, `out-of-stock`, `discontinued`, `not-found`, `unknown`. `Relevant=no` requires an official source and a short reason in `Relevance evidence`. Before any negative derived status, include a `manufacturer-shop` row; when no direct shop exists, use `Relevant=no` with official evidence. Run `validate_project.py --gate availability-review`; the summary is derived from rows and is never an agent-authored absolute `unavailable` claim.

## Total cost of ownership

| Model/SKU | Required accessories | Service/consumables | Other costs | Horizon | TCO |
|---|---|---|---|---|---:|

<!-- research-purchase:section=delivered-cost-gaps -->
## Partial delivered-cost evidence

| Model/SKU | Known components | Missing components | Current subtotal | Currency | Estimate allowed: yes / no | Decision impact | Checked |
|---|---|---|---:|---|---|---|---|

<!-- research-purchase:section=offer-lifecycle -->
## Offer lifecycle

| Offer ID | Model/SKU | Seller/source | State: active / sold / withdrawn / expired / unknown | First seen | Last checked | Supersedes / replaced by | Revalidate when |
|---|---|---|---|---|---|---|---|
