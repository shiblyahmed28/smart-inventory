# Inventory Optimization Design

Optimization consumes authorized inventory, forecast, reservation, lead-time, capacity and transfer data.

## Initial CPU-friendly approach
Use deterministic heuristics plus linear/integer optimization only where justified.
Start with a transparent baseline:
1. compute available-to-project;
2. identify projected shortages;
3. identify transferable excess;
4. account for transfer lead time and capacity;
5. produce ranked transfer/reorder candidates;
6. show evidence and assumptions.

Do not let optimization directly post transactions. Recommendations must use existing transfer/requisition workflows.
