from app.services.vector_store import VectorStore


def is_real_quantity(qty: str) -> bool:
    """
    Checks if a quantity value is a real usable number.
    RF, NP, AR and 0 are not real quantities.
    """
    if not qty:
        return False
    qty = str(qty).strip()
    non_quantities = {"RF", "NP", "AR", "0", ""}
    if qty in non_quantities:
        return False
    return qty.isdigit() and int(qty) > 0


def normalize_part_number(pn: str) -> str:
    """
    Normalizes a part number for comparison.
    Handles different dash characters and case.

    Args:
        pn: part number string

    Returns:
        Normalized part number string
    """
    if not pn:
        return ""
    # Replace unicode dash with regular dash
    pn = pn.replace("−", "-")
    # Remove spaces
    pn = pn.replace(" ", "")
    # Uppercase
    return pn.upper()


def is_part_number_match(query_pn: str, result_pn: str) -> bool:
    """
    Checks if two part numbers refer to the same part.
    Handles partial matches and normalization.

    Args:
        query_pn: the part number we're looking for
        result_pn: the part number from search results

    Returns:
        True if they match
    """
    norm_query = normalize_part_number(query_pn)
    norm_result = normalize_part_number(result_pn)

    # Exact match
    if norm_query == norm_result:
        return True

    # One contains the other (handles partial matches)
    if norm_query in norm_result or norm_result in norm_query:
        return True

    return False


def resolve_quantity(part_number: str, store: VectorStore) -> dict:
    """
    Resolves the final quantity for a part number by:
    1. Searching all documents for this part
    2. Separating IPC and ITEM results
    3. Applying priority: ITEM Q300 → IPC aggregated → 0

    Args:
        part_number: the part number to resolve
        store: the VectorStore instance to search

    Returns:
        Dictionary with resolution details
    """
    # Search with higher top_k to cast wider net
    # Also lower similarity threshold for short part numbers
    results = store.search(part_number, top_k=20)

    # Separate results by document type
    ipc_matches = []
    item_matches = []

    for result in results:
        # Get part number from result
        result_pn = (
            result.get("part_number") or
            result.get("tool_part_number", "")
        )

        # Check part number match (exact or near-exact)
        if not is_part_number_match(part_number, result_pn):
            continue

        # Separate by document type
        if "part_number" in result:
            ipc_matches.append(result)
        elif "tool_part_number" in result:
            item_matches.append(result)

    # --- Apply priority logic ---

    # Priority 1: ITEM Q300 quantity
    item_quantity = "0"
    item_source = ""
    for match in item_matches:
        qty = str(match.get("q300_qty", "0"))
        if is_real_quantity(qty):
            item_quantity = qty
            item_source = match.get("source_file", "")
            break

    # Priority 2: IPC aggregated quantity
    ipc_quantities = []
    ipc_total = 0
    for match in ipc_matches:
        qty = str(match.get("quantity", "0"))
        if is_real_quantity(qty):
            ipc_quantities.append({
                "quantity": qty,
                "source_file": match.get("source_file", ""),
                "item_number": match.get("item_number", ""),
                "figure": match.get("figure", "")
            })
            ipc_total += int(qty)

    # Apply final priority
    if is_real_quantity(item_quantity):
        final_quantity = item_quantity
        source = f"ITEM (Q300) from {item_source}"
    elif ipc_total > 0:
        final_quantity = str(ipc_total)
        source = f"IPC (aggregated from {len(ipc_quantities)} occurrences)"
    else:
        final_quantity = "0"
        source = "Not found in any document"

    return {
        "part_number": part_number,
        "final_quantity": final_quantity,
        "source": source,
        "item_quantity": item_quantity,
        "ipc_quantities": ipc_quantities,
        "ipc_total": ipc_total,
        "all_matches": len(ipc_matches) + len(item_matches)
    }