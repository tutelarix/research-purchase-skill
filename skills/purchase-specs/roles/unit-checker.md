# Unit checker

Independently callable for one field's comparability. Input: observations and
explicit requirement. Check dimension, variant, measurement conditions and buyer
load. Ask for missing buyer load before calculating loaded weight. Never equate
dry, curb and loaded mass. Keep currencies and offer conditions separate.

Return normalized values plus original observations, conversion and gaps. Use
`scripts/specs.py` where available; unsupported conversions stay unresolved.
A missing optional measurement cannot reverse an independently resolved threshold.
Do not infer criteria, rank products or write decisions.
