# Test Coverage Matrix

## Feature → Test Type → Test Case → Result

### Authentication
| Feature | Unit | API | Integration | E2E | Security | UI |
|---------|------|-----|-------------|-----|----------|-----|
| Login | PASS | PASS | PASS | PASS | PASS | PASS |
| Logout | PASS | PASS | PASS | PASS | PASS | PASS |
| Password Reset | PASS | PASS | N/A | N/A | PASS | PASS |
| Rate Limiting | PASS | PASS | N/A | N/A | PASS | N/A |
| Account Lockout | PASS | PASS | N/A | N/A | PASS | N/A |
| CSRF Protection | N/A | PASS | N/A | N/A | PASS | PASS |

### User Management
| Feature | Unit | API | Integration | E2E | Security | UI |
|---------|------|-----|-------------|-----|----------|-----|
| List Users | PASS | PASS | PASS | PASS | PASS | PASS |
| Create User | PASS | PASS | PASS | PASS | PASS | PASS |
| Edit User | PASS | PASS | PASS | PASS | PASS | PASS |
| Delete User | PASS | PASS | PASS | PASS | PASS | PASS |
| Force Logout | N/A | PASS | N/A | N/A | PASS | PASS |
| Mass Assignment | N/A | PASS | N/A | N/A | PASS | N/A |
| Permission Check | PASS | PASS | N/A | N/A | PASS | N/A |

### Roles & RBAC
| Feature | Unit | API | Integration | E2E | Security | UI |
|---------|------|-----|-------------|-----|----------|-----|
| List Roles | N/A | FAIL | N/A | N/A | FAIL | PASS |
| Create Role | N/A | FAIL | N/A | N/A | FAIL | PASS |
| Edit Role | N/A | FAIL | N/A | N/A | FAIL | PASS |
| Delete Role | N/A | FAIL | N/A | N/A | FAIL | PASS |
| Permission Check | N/A | FAIL | N/A | N/A | FAIL | N/A |
| Role Assignment | PASS | PASS | PASS | PASS | PASS | PASS |

### Organization & Warehouse
| Feature | Unit | API | Integration | E2E | Security | UI |
|---------|------|-----|-------------|-----|----------|-----|
| Warehouse CRUD | PASS | PASS | PASS | PASS | PASS | PASS |
| Location CRUD | PASS | PASS | PASS | PASS | PASS | PASS |
| Org Isolation | PASS | PASS | N/A | N/A | PASS | N/A |

### Master Data
| Feature | Unit | API | Integration | E2E | Security | UI |
|---------|------|-----|-------------|-----|----------|-----|
| Categories CRUD | PASS | PASS | PASS | PASS | PASS | PASS |
| Brands CRUD | PASS | PASS | PASS | PASS | PASS | PASS |
| Manufacturers CRUD | PASS | PASS | PASS | PASS | PASS | PASS |
| UOM CRUD | PASS | PASS | PASS | PASS | PASS | PASS |
| Item Types CRUD | PASS | PASS | PASS | PASS | PASS | PASS |
| Suppliers CRUD | PASS | PASS | PASS | PASS | PASS | PASS |
| Items CRUD | PASS | PASS | PASS | PASS | PASS | PASS |

### Inventory
| Feature | Unit | API | Integration | E2E | Security | UI |
|---------|------|-----|-------------|-----|----------|-----|
| Stock Receipt | PASS | PASS | PASS | PASS | PASS | PASS |
| Stock Issue | PASS | PASS | PASS | PASS | PASS | PASS |
| Negative Stock Prevention | PASS | PASS | PASS | PASS | PASS | N/A |
| Stock Balances | PASS | PASS | PASS | PASS | PASS | PASS |
| Inventory Units | PASS | PASS | N/A | N/A | PASS | PASS |
| Bulk Stock | PASS | PASS | N/A | N/A | PASS | N/A |
| Warehouse Scope | PASS | PASS | N/A | N/A | **FAIL** | N/A |

### Barcode & QR
| Feature | Unit | API | Integration | E2E | Security | UI |
|---------|------|-----|-------------|-----|----------|-----|
| Bulk Generation | PASS | PASS | PASS | PASS | PASS | PASS |
| Barcode Image | FAIL* | PASS | N/A | N/A | WARN | PASS |
| QR Image | FAIL* | PASS | N/A | N/A | WARN | PASS |
| Generation History | PASS | PASS | PASS | PASS | PASS | PASS |
| Org Isolation | PASS | PASS | N/A | N/A | PASS | N/A |
| Auth Required | N/A | PASS | N/A | N/A | PASS | N/A |

*Note: Pre-existing test failures for barcode/QR image format (returns PDF instead of PNG)

### Requisitions Workflow
| Feature | Unit | API | Integration | E2E | Security | UI |
|---------|------|-----|-------------|-----|----------|-----|
| Create Reqn | PASS | PASS | PASS | PASS | PASS | PASS |
| Approve Reqn | PASS | PASS | PASS | PASS | PASS | PASS |
| Reject Reqn | PASS | PASS | PASS | PASS | PASS | PASS |
| Cancel Reqn | PASS | PASS | PASS | PASS | PASS | PASS |
| Issue Reqn | PASS | PASS | PASS | PASS | PASS | PASS |
| Warehouse Scope | PASS | PASS | N/A | N/A | PASS | N/A |

### Transfers Workflow
| Feature | Unit | API | Integration | E2E | Security | UI |
|---------|------|-----|-------------|-----|----------|-----|
| Create Transfer | PASS | PASS | PASS | PASS | PASS | PASS |
| Approve Transfer | PASS | PASS | PASS | PASS | PASS | PASS |
| Dispatch Transfer | PASS | PASS | PASS | PASS | PASS | PASS |
| Receive Transfer | PASS | PASS | PASS | PASS | PASS | PASS |

### Audits
| Feature | Unit | API | Integration | E2E | Security | UI |
|---------|------|-----|-------------|-----|----------|-----|
| Create Audit | PASS | PASS | PASS | PASS | PASS | PASS |
| Audit Actions | PASS | PASS | PASS | PASS | PASS | PASS |

### Reorder & Putaway
| Feature | Unit | API | Integration | E2E | Security | UI |
|---------|------|-----|-------------|-----|----------|-----|
| Reorder Policy | PASS | PASS | PASS | PASS | PASS | PASS |
| Putaway Recommendations | PASS | PASS | N/A | N/A | PASS | PASS |

### Dashboard & Reporting
| Feature | Unit | API | Integration | E/A | Security | UI |
|---------|------|-----|-------------|-----|----------|-----|
| Dashboard | PASS | PASS | PASS | PASS | PASS | PASS |
| Inventory Report | PASS | PASS | PASS | PASS | PASS | PASS |
| Report Export (CSV) | PASS | PASS | PASS | PASS | PASS | PASS |
| Monthly Snapshot | PASS | PASS | PASS | PASS | PASS | PASS |

### Notifications
| Feature | Unit | API | Integration | E2E | Security | UI |
|---------|------|-----|-------------|-----|----------|-----|
| View Notifications | PASS | PASS | N/A | N/A | PASS | PASS |
| Mark Read | PASS | PASS | N/A | N/A | PASS | PASS |

### Settings
| Feature | Unit | API | Integration | E2E | Security | UI |
|---------|------|-----|-------------|-----|----------|-----|
| System Settings | PASS | PASS | PASS | PASS | PASS | PASS |
| Email Config | PASS | PASS | PASS | PASS | PASS | PASS |
| Sensitive Settings | N/A | FAIL | N/A | N/A | FAIL | N/A |

### Security & History
| Feature | Unit | API | Integration | E2E | Security | UI |
|---------|------|-----|-------------|-----|----------|-----|
| Audit Log | PASS | PASS | N/A | N/A | PASS | PASS |
| Login History | PASS | PASS | PASS | PASS | PASS | PASS |
| Security Events | N/A | FAIL | N/A | N/A | FAIL | N/A |
| Password Policy | PASS | PASS | N/A | N/A | PASS | PASS |

### Hardware
| Feature | Unit | API | Integration | E2E | Security | UI |
|---------|------|-----|-------------|-----|----------|-----|
| Device Registry | PASS | PASS | N/A | N/A | PASS | PASS |
| Event Injection | PASS | PASS | N/A | N/A | PASS | PASS |

### Imports & Integrations
| Feature | Unit | API | Integration | E2E | Security | UI |
|---------|------|-----|-------------|-----|----------|-----|
| Import Processing | PASS | PASS | PASS | PASS | PASS | PASS |
| External Mapping | PASS | PASS | N/A | N/A | PASS | PASS |

### AI & Advanced
| Feature | Unit | API | Integration | E2E | Security | UI |
|---------|------|-----|-------------|-----|----------|-----|
| AI Insights | PASS | PASS | PASS | PASS | PASS | PASS |

### Misc Features
| Feature | Unit | API | Integration | E2E | Security | UI |
|---------|------|-----|-------------|-----|----------|-----|
| Search | PASS | PASS | N/A | N/A | PASS | PASS |
| Dropdown Options | PASS | PASS | N/A | N/A | PASS | PASS |
| Health Check | PASS | PASS | N/A | N/A | PASS | N/A |
