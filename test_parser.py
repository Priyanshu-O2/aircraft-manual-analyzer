from app.services.vector_store import VectorStore
from app.services.quantity_resolver import resolve_quantity
from app.services.ipc_llm_parser import parse_ipc_with_llm
from app.services.item_llm_parser import parse_item_with_llm
from app.services.amm_llm_parser import parse_amm_with_llm

# Load all documents
print("Loading all documents...\n")

ipc_files = [
    "data/documents/Q300.AIPC[74].AIPC32-41-00-06.pdf",
    "data/documents/Q300.AIPC[74].AIPC53-40-00-35.pdf",
    "data/documents/Q300.AIPC[74].AIPC57-51-00-05.pdf",
]

all_documents = []

for path in ipc_files:
    result = parse_ipc_with_llm(path)
    all_documents.extend(result["parts"])
    print(f"IPC: {result['total_parts']} parts — {result['file_name']}")

item_result = parse_item_with_llm("data/documents/ITEM_Merged.pdf")
all_documents.extend(item_result["tools"])
print(f"ITEM: {item_result['total_tools']} tools")

amm_result = parse_amm_with_llm("data/documents/Q300_AMM_Tooling_GSE_samples.pdf")
all_documents.extend(amm_result["tools"])
print(f"AMM: {amm_result['total_tools']} tools")

# Build vector store
store = VectorStore()
store.add_documents(all_documents)

print(f"\nTotal indexed: {store.index.ntotal} vectors")

# Test resolution — GSB0700010 should come from ITEM (priority 1)
print("\n=== QUANTITY RESOLUTION ACROSS ALL 3 DOC TYPES ===\n")

test_parts = [
    "GSB0700010",
    "GSB0700008",
    "GSB0700009",
    "AN960D10L",
]

for pn in test_parts:
    result = resolve_quantity(pn, store)
    print(f"Part    : {result['part_number']}")
    print(f"Qty     : {result['final_quantity']}")
    print(f"Source  : {result['source']}")
    print()
