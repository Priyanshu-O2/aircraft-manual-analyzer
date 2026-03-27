from app.parsers.pdf_extractor import extract_text_from_pdf

result = extract_text_from_pdf("data/documents/ANTI COLLISION LIGHT POWER SUPPLY.pdf")

for page in result["pages"]:
    print(f"\n--- PAGE {page['page_number']} ---")
    print(page["text"][:500])







# from app.services.vector_store import VectorStore
# from app.services.quantity_resolver import resolve_quantity
#
# # Load existing index
# store = VectorStore()
# store.load()
#
# print("=== QUANTITY RESOLUTION TESTS ===\n")
#
# test_parts = [
#     "AN960D10L",
#     "GSB0700010",
#     "NAS1304-10",
#     "DSC429",
#     "MS21042-3",
# ]
#
# for part_number in test_parts:
#     result = resolve_quantity(part_number, store)
#
#     print(f"Part Number  : {result['part_number']}")
#     print(f"Final Qty    : {result['final_quantity']}")
#     print(f"Source       : {result['source']}")
#     print(f"ITEM Q300    : {result['item_quantity']}")
#     print(f"IPC matches  : {len(result['ipc_quantities'])}")
#
#     if result['ipc_quantities']:
#         print("IPC breakdown:")
#         for ipc in result['ipc_quantities']:
#             print(f"  Fig {ipc['figure']} Item {ipc['item_number']}: "
#                   f"qty={ipc['quantity']} ({ipc['source_file']})")
#
#     print()