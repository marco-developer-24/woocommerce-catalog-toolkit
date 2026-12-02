# Catalog preparation workspace — product workflow proposal

## Purpose

The toolkit prepares supplier data for a controlled WooCommerce new-product import. It is not intended to become a general-purpose importer or a live store-management client.

The primary workflow should optimize the operator's decisions across a supplier catalog: identify viable new products, compare commercial data, resolve category destinations, and produce an auditable import file.

## Product principles

1. **One catalog, one working surface.** Product search, sorting, filtering, and selection operate across the complete supplier dataset, not independently inside category panels.
2. **Selection is explicit.** Products start unselected. Sorting, filtering, paging, and changing the active category must never change selection.
3. **Technical eligibility is independent from commercial choice.** READY, REVIEW, BLOCKED, and EXISTING describe data/match status. SELECTED is a separate operator decision.
4. **Supplier price is the commercial reference.** The UI must display the supplier's current price, not a price from the existing WooCommerce export.
5. **Category mapping is a separate task.** Product selection and supplier-to-store category mapping must not be hidden inside the same interaction.
6. **Export is a controlled hand-off.** The toolkit creates a reviewable WooCommerce CSV; it does not publish products or write to the store.
7. **Ambiguity must be visible.** Missing, malformed, ambiguous, or stale source data must not be silently normalized into a confident result.

## Proposed workflow

### 1. Sources and mapping

- Load the supplier CSV and optional WooCommerce product export.
- Confirm source columns and record the selected mappings.
- Show the supplier file identity and WooCommerce snapshot identity where available.
- Clearly state when no store export was supplied; in that mode, existing-SKU detection and destination-category verification are unavailable.

### 2. Validation and comparison

- Classify every supplier row as READY, REVIEW, BLOCKED, or EXISTING.
- Keep classification rules in the domain layer, independent of the UI.
- Show counts and explain why a row is not eligible.
- A stale or incomplete WooCommerce export remains an explicit limitation, not an implied live check.

### 3. Global product-selection workspace

The primary surface is a dense, sortable, filterable table spanning all supplier rows.

Initial columns:
- Selection checkbox
- Product name
- Supplier SKU
- Supplier price
- Supplier stock, when mapped
- Supplier category
- Technical status
- Short reason / issue indicator

Required interactions:
- Global sorting by supplier price, product name, SKU, and category.
- Global text search across product name and SKU.
- Combinable filters for technical status and supplier category.
- Optional stock and price-range filters only after the base table is stable.
- Clear active-filter state and a visible result count.
- Selection persists when filters, sorting, category scope, or pagination change.
- Bulk selection is out of scope for the first iteration; no implicit category quotas or auto-selection.
- Product detail is opened on demand and does not require a permanent third column.
- Missing or invalid supplier prices remain visible and sort after valid prices in either price direction.

The table must be backed by a domain/query model that returns a globally ordered and filtered result set. UI row construction must not implement business parsing or classification rules.

### 4. Category destination mapping

A dedicated mapping view lists each distinct supplier category once, with:
- Supplier category
- Suggested WooCommerce destination, if any
- Match confidence/type
- Confirmation state
- Number of selected products affected

A suggestion is not a confirmation. Manual changes invalidate prior confirmation. A product is exportable only when selected, technically READY, and covered by a confirmed destination.

### 5. Review and export

Before download, show:
- Selected products
- Exportable products
- Selected products excluded from export, grouped by reason
- Missing or unconfirmed category destinations
- Export schema/column preview

The export contract must be explicit and tested. The current implementation produces a minimal simple-product CSV; it must not imply that stock, descriptions, images, attributes, brands, or variable-product data are included unless those fields are actually mapped, validated, and exported.

## Data and export contract

The first supported export target remains **new simple products**.

Minimum fields currently supported:
- SKU
- Name
- Regular price
- Published
- Type
- Categories

Important constraints:
- Existing SKUs must never be emitted as new-product rows.
- Duplicate or missing supplier SKUs must not be exported.
- Products without a confirmed destination must not be exported.
- The export must remain unpublished by default.
- Supplier stock is currently an eligibility input, not an exported stock value. The UI and documentation must say so until stock export is implemented.
- Additional fields (description, short description, images, stock, attributes, brands, shipping, tax, and variations) require separate mapping, validation, and fixture coverage before being advertised as supported.

## Engineering requirements

- Centralize supplier-number parsing so validation, display, sorting, and export use the same interpretation.
- Do not guess ambiguous numeric formats. Preserve raw input and report an actionable issue when interpretation is uncertain.
- Keep domain logic independent of NiceGUI.
- Add unit tests for filtering, sorting, selection persistence, category confirmation, and export eligibility.
- Add representative fixtures for decimal and thousands separators, blanks, malformed prices, duplicate SKUs, missing stock, and stale/missing store snapshots.
- Keep the UI responsive for catalogs in the low thousands of rows; avoid constructing every product detail view eagerly.
- Preserve a usable table with horizontal scrolling on narrow screens rather than shrinking important commercial values until unreadable.

## Acceptance criteria for the first workspace iteration

1. Sorting by supplier price is global across all categories.
2. A category filter narrows the same global result set; it does not create separate category-local ordering.
3. Status and category filters can be combined.
4. Selection remains unchanged after any sort or filter operation.
5. Valid prices sort numerically; missing/invalid values remain visible at the end in both directions.
6. Price display, sorting, and validation share one parser and agree on each fixture.
7. Category mapping and confirmation can be reviewed without opening every category's product list.
8. Export preview explains exactly which selected products are excluded and why.
9. The generated CSV contains only supported fields and only eligible, selected, category-confirmed new simple products.

## Deliberately out of scope

- Direct WooCommerce API writes or publishing.
- Product updates and synchronization.
- Variable products.
- Automatic category creation.
- Bulk auto-selection, quotas, or price-based selection.
- Supplier-feed scheduling or unattended imports.
