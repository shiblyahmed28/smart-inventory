# Transaction Rules

Inventory-affecting operations must be atomic.

Typical sequence:
1. validate actor scope/permission;
2. lock/select affected balance rows where required;
3. validate available quantities;
4. create transaction header/lines;
5. create immutable movement rows;
6. update balance projection;
7. create audit/domain event;
8. commit.

On any failure, roll back the entire operation.
