# Scope Model

Effective access is calculated from organization membership + role assignment + permissions + warehouse scope.

Phase 1 uses role -> warehouse scope. A future user-role warehouse override may be added if required.

Every protected inventory/report/dashboard query must apply the caller's effective warehouse scope server-side.
