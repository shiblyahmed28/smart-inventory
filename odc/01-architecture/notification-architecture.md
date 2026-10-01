# Notification Architecture

Business actions generate normalized events. Notification rules map events to recipients and channels.

Channels:
- In-app
- Email initially
- SMS later

Recipients can be:
- Role
- Specific user
- Warehouse-role context
- Additional email addresses

Notification delivery is separately tracked from the in-app notification record so failed email delivery does not erase the business event.
