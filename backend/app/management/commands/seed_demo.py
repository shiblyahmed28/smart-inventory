from django.core.management.base import BaseCommand
from django.contrib.auth.models import User
from django.utils import timezone
import os
from decimal import Decimal
from app.models import *
from app.services import post_stock_transaction

PERMS = [
    ('USER_VIEW','Users','View Users'),('USER_CREATE','Users','Create Users'),('USER_EDIT','Users','Edit Users'),('USER_DEACTIVATE','Users','Deactivate Users'),
    ('ROLE_VIEW','RBAC','View Roles'),('ROLE_CREATE','RBAC','Create Roles'),('ROLE_EDIT','RBAC','Edit Roles'),
    ('WAREHOUSE_VIEW','Warehouse','View Warehouses'),('WAREHOUSE_CREATE','Warehouse','Create Warehouses'),('WAREHOUSE_EDIT','Warehouse','Edit Warehouses'),
    ('ITEM_VIEW','Items','View Items'),('ITEM_CREATE','Items','Create Items'),('ITEM_EDIT','Items','Edit Items'),
    ('STOCK_VIEW','Inventory','View Stock'),('STOCK_IN','Inventory','Stock In'),('STOCK_OUT','Inventory','Stock Out'),('STOCK_OPENING','Inventory','Opening Stock'),
    ('REQUISITION_CREATE','Workflow','Create Requisition'),('REQUISITION_APPROVE','Workflow','Approve Requisition'),
    ('TRANSFER_CREATE','Workflow','Create Transfer'),('TRANSFER_APPROVE','Workflow','Approve Transfer'),('TRANSFER_RECEIVE','Workflow','Receive Transfer'),
    ('AUDIT_VIEW','Audit','View Audit Log'),('AUDIT_CREATE','Audit','Create Audit'),('AUDIT_PERFORM','Audit','Perform Audit'),('AUDIT_APPROVE','Audit','Approve Audit'),
    ('REPORT_VIEW','Reporting','View Reports'),('REPORT_EXPORT','Reporting','Export Reports'),
    ('DASHBOARD_VIEW','Dashboard','View Dashboard'),('MANAGEMENT_DASHBOARD_VIEW','Dashboard','View Management Dashboard'),
    ('SETTINGS_VIEW','Settings','View Settings'),('SETTINGS_MANAGE','Settings','Manage Settings'),
    ('AI_MANAGE','AI','Manage AI'),('AI_EXECUTE','AI','Execute AI Tools'),
]

class Command(BaseCommand):
    help = 'Create deterministic demo data for local/test deployments.'

    def handle(self, *args, **kwargs):
        org, _ = Organization.objects.get_or_create(code='DEMO', defaults={'name_en':'Spectrum Demo Organization','name_bn':'স্পেকট্রাম ডেমো প্রতিষ্ঠান','currency_code':'BDT','timezone':'Asia/Dhaka'})
        OrganizationBranding.objects.get_or_create(organization=org)
        for code, module, name in PERMS:
            PermissionDef.objects.get_or_create(code=code, defaults={'module':module,'action':code.split('_')[-1].lower(),'name_en':name,'name_bn':name,'is_system':True})
        all_permissions = list(PermissionDef.objects.all())

        ADMIN_USERNAME = os.getenv("ADMIN_USERNAME", "admin")
        ADMIN_EMAIL = os.getenv("ADMIN_EMAIL", "admin@example.local")
        ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD", "Admin123!")
        STAFF_PASSWORD = os.getenv("STAFF_PASSWORD", "Demo123!")

        admin, created = User.objects.get_or_create(
            username=ADMIN_USERNAME,
            defaults={
                'email': ADMIN_EMAIL,
                'first_name': 'System',
                'last_name': 'Administrator',
                'is_superuser': True,
                'is_staff': True,
            }
        )
        if created:
            admin.set_password(ADMIN_PASSWORD)
            admin.save()
        else:
            admin.is_superuser = True
            admin.is_staff = True
            admin.set_password(ADMIN_PASSWORD)
            admin.save(update_fields=['is_superuser', 'is_staff', 'password'])
        UserProfile.objects.get_or_create(user=admin, defaults={'employee_id':'ADM-001','designation':'Administrator','department':'IT','preferred_language':'en','theme':'spectrum'})
        OrganizationMembership.objects.get_or_create(user=admin, organization=org, defaults={'employee_code':'ADM-001','designation':'Administrator','department':'IT'})

        warehouses=[]
        for code,name in [('A','Warehouse A'),('B','Warehouse B'),('C','Warehouse C')]:
            w,_=Warehouse.objects.get_or_create(organization=org, code=code, defaults={'name_en':name,'name_bn':name,'address_en':f'Demo address for {name}'})
            warehouses.append(w)
        locs=[]
        for w in warehouses:
            zone,_=Location.objects.get_or_create(warehouse=w,code='Z1',defaults={'location_type':'ZONE','name_en':'Zone 1','name_bn':'জোন ১'})
            rack,_=Location.objects.get_or_create(warehouse=w,code='R1',defaults={'location_type':'RACK','name_en':'Rack 1','name_bn':'র‍্যাক ১','parent':zone,'capacity_quantity':Decimal('1000')})
            shelf,_=Location.objects.get_or_create(warehouse=w,code='S1',defaults={'location_type':'SHELF','name_en':'Shelf 1','name_bn':'শেল্ফ ১','parent':rack,'capacity_quantity':Decimal('500')})
            locs.append((w, shelf))

        category,_=Category.objects.get_or_create(organization=org,code='STATIONERY',defaults={'name_en':'Stationery','name_bn':'স্টেশনারি'})
        category2,_=Category.objects.get_or_create(organization=org,code='ELECTRONICS',defaults={'name_en':'Electronics','name_bn':'ইলেকট্রনিক্স'})
        piece,_=UOM.objects.get_or_create(organization=org,code='PCS',defaults={'name_en':'Piece','name_bn':'পিস','symbol':'pcs'})
        box,_=UOM.objects.get_or_create(organization=org,code='BOX',defaults={'name_en':'Box','name_bn':'বক্স','symbol':'box'})
        pen_type,_=ItemType.objects.get_or_create(organization=org,code='PEN',defaults={'category':category,'name_en':'Pen','name_bn':'কলম','tracking_mode':'BULK','base_uom':piece})
        laptop_type,_=ItemType.objects.get_or_create(organization=org,code='LAPTOP',defaults={'category':category2,'name_en':'Laptop','name_bn':'ল্যাপটপ','tracking_mode':'SERIALIZED','base_uom':piece})
        brand,_=Brand.objects.get_or_create(organization=org,code='MATADOR',defaults={'name_en':'Matador','name_bn':'ম্যাটাডোর'})
        maker,_=Manufacturer.objects.get_or_create(organization=org,code='DEMO-MFG',defaults={'name_en':'Demo Manufacturer','name_bn':'ডেমো প্রস্তুতকারক'})
        supplier,_=Supplier.objects.get_or_create(organization=org,code='SUP-001',defaults={'name_en':'Demo Supplier','name_bn':'ডেমো সরবরাহকারী','email':'supplier@example.local'})
        pen,_=Item.objects.get_or_create(organization=org,sku='STA-PEN-MAT-BLU-001',defaults={'item_type':pen_type,'category':category,'name_en':'Matador Ball Pen Blue 0.5mm','name_bn':'ম্যাটাডোর বল পেন নীল ০.৫ মিমি','brand':brand,'manufacturer':maker,'default_supplier':supplier})
        laptop,_=Item.objects.get_or_create(organization=org,sku='ELE-LAP-DEMO-001',defaults={'item_type':laptop_type,'category':category2,'name_en':'Demo Business Laptop','name_bn':'ডেমো বিজনেস ল্যাপটপ','brand':brand,'manufacturer':maker,'default_supplier':supplier})
        UOMConversion.objects.get_or_create(organization=org,item=pen,from_uom=box,to_uom=piece,defaults={'factor':Decimal('100')})

        for code,name,perms in [
            ('SUPER_ADMIN','Super Admin',all_permissions),
            ('STORE_IN_CHARGE','Store In-Charge',PermissionDef.objects.filter(code__in=['WAREHOUSE_VIEW','ITEM_VIEW','STOCK_VIEW','STOCK_IN','STOCK_OUT','STOCK_OPENING','REQUISITION_CREATE','REQUISITION_APPROVE','TRANSFER_CREATE','TRANSFER_APPROVE','TRANSFER_RECEIVE','AUDIT_CREATE','AUDIT_PERFORM','AUDIT_APPROVE','AUDIT_VIEW','REPORT_VIEW','REPORT_EXPORT','DASHBOARD_VIEW','MANAGEMENT_DASHBOARD_VIEW'])),
            ('STORE_APPROVER','Store Approver',PermissionDef.objects.filter(code__in=['WAREHOUSE_VIEW','ITEM_VIEW','STOCK_VIEW','REQUISITION_APPROVE','TRANSFER_APPROVE','AUDIT_APPROVE','REPORT_VIEW','DASHBOARD_VIEW'])),
            ('STORE_WORKER','Store Worker',PermissionDef.objects.filter(code__in=['WAREHOUSE_VIEW','ITEM_VIEW','STOCK_VIEW','STOCK_IN','STOCK_OUT','REQUISITION_CREATE','REPORT_VIEW','DASHBOARD_VIEW'])),
            ('MANAGER','Manager',PermissionDef.objects.filter(code__in=['WAREHOUSE_VIEW','ITEM_VIEW','STOCK_VIEW','REQUISITION_APPROVE','TRANSFER_APPROVE','AUDIT_APPROVE','REPORT_VIEW','REPORT_EXPORT','DASHBOARD_VIEW','MANAGEMENT_DASHBOARD_VIEW'])),
        ]:
            role,_=Role.objects.get_or_create(organization=org,code=code,defaults={'name_en':name,'name_bn':name,'is_system_role':True,'is_super_admin_role':code=='SUPER_ADMIN'})
            for p in perms: RolePermission.objects.get_or_create(role=role,permission=p)
            for w in warehouses:
                RoleWarehouseScope.objects.get_or_create(role=role,warehouse=w)

        # Staff users for demonstrations.
        staff = [
            ('incharge','incharge@example.local','Store In-Charge','STORE_IN_CHARGE'),
            ('approver','approver@example.local','Store Approver','STORE_APPROVER'),
            ('worker','worker@example.local','Store Worker','STORE_WORKER'),
            ('manager','manager@example.local','Manager','MANAGER'),
        ]
        for username,email,designation,role_code in staff:
            u,created=User.objects.get_or_create(username=username,defaults={'email':email,'first_name':username.title(),'last_name':'Demo'})
            if created: u.set_password(STAFF_PASSWORD)
            u.is_active=True; u.save()
            UserProfile.objects.get_or_create(user=u,defaults={'employee_id':username.upper(),'designation':designation,'department':'Store'})
            OrganizationMembership.objects.get_or_create(user=u,organization=org,defaults={'employee_code':username.upper(),'designation':designation,'department':'Store'})
            role=Role.objects.get(organization=org,code=role_code)
            for w in warehouses:
                UserRoleAssignment.objects.get_or_create(user=u,role=role,warehouse=w)

        # Seed realistic stock once.
        if not InventoryBalance.objects.filter(organization=org).exists():
            for idx,(w,shelf) in enumerate(locs):
                tx_user = admin
                qty = Decimal(str(100 + idx*50))
                post_stock_transaction(user=tx_user,warehouse=w,operation='OPENING',item=pen,quantity=qty,location=shelf,unit_cost=Decimal('10'),lot_number=f'PEN-{idx+1}')
            # Add a few serialized laptops with system identifiers.
            for n in range(1,4):
                unit=InventoryUnit.objects.create(organization=org,item=laptop,oid=f'LAP-DEMO-{n:04d}',quantity=Decimal('1'),status='AVAILABLE',condition='GOOD',current_location=locs[0][1])
                InventoryIdentifier.objects.create(organization=org,inventory_unit=unit,item=laptop,identifier_type='BARCODE',identifier_value=f'LAPDEMO{n:04d}',is_system_generated=True,is_primary=True)
                post_stock_transaction(user=admin,warehouse=locs[0][0],operation='RECEIPT',item=laptop,quantity=Decimal('1'),location=locs[0][1],unit_cost=Decimal('65000'),inventory_unit=unit)
            for w in warehouses:
                ItemWarehousePolicy.objects.get_or_create(organization=org,item=pen,warehouse=w,defaults={'reorder_point':Decimal('120'),'maximum_stock':Decimal('500'),'reorder_quantity':Decimal('200')})

        # AI foundation defaults: offline mock provider off by default (admin toggle to enable).
        PermissionDef.objects.get_or_create(code='AI_MANAGE', defaults={'module':'AI','action':'manage','name_en':'Manage AI','name_bn':'AI পরিচালনা','is_system':True})
        PermissionDef.objects.get_or_create(code='AI_EXECUTE', defaults={'module':'AI','action':'execute','name_en':'Execute AI Tools','name_bn':'AI টুল কার্যান্বয়ন','is_system':True})
        AIModelVersion.objects.get_or_create(provider='mock', model='mock-simple', version='v1',
                                             defaults={'description':'Deterministic offline mock provider','is_active':True,'is_offline_capable':True,'is_default':True})
        SystemSetting.objects.update_or_create(organization=org, key='ai.enabled', warehouse=None,
                                               defaults={'value_json': True, 'is_sensitive': False, 'scope_type': 'ORGANIZATION'})
        self.stdout.write(self.style.SUCCESS(f'Demo data ready. {ADMIN_USERNAME}/{ADMIN_PASSWORD} and incharge|approver|worker|manager with {STAFF_PASSWORD}'))
