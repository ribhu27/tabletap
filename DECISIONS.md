# TableTap: Decision Notes

Rishav Sinha

## Decision 1: Each restaurant gets its own database area

Each restaurant has its own tables and its own database role. The role can only open that restaurant's area. The server switches to the right role for each request.

**Rejected:** One shared set of tables with a `restaurant_id` column.

**Why:** One missed filter in the code would leak guests to another restaurant. With separate areas, the database blocks it.

## Decision 2: The database prevents double bookings

The database has a rule that stops two confirmed bookings on the same table from overlapping. The server just saves the booking. If the time is taken, the guest gets "already booked".

**Rejected:** Checking if the table is free first, then saving.

**Why:** Two requests at the same moment can both pass the check. The database rule handles that case.

## Least sure about

Switching roles on reused connections. I tested that one restaurant's role does not carry over, but if a future query skips the switch, the separation breaks.

## Assumptions

**Restaurant leaves:** Its token stops working. Its data is kept.
**Re-adding a removed restaurant:** Not supported. It fails with an error.
**Tables:** Fixed when the restaurant is added. Cannot be changed later.
**Opening hours:** Not checked.
**Booking length:** 2 hours.
**Time zone:** One per restaurant. Times need a UTC offset, such as +05:30.
**Cancelled bookings:** Kept, marked cancelled. Cancelling twice is harmless.
**Party size:** Must fit the table.
**Guest name:** 1 to 100 characters.
**Tokens:** Fixed per restaurant, stored as hashes. Demo tokens are for local use only.
**Security:** No TLS or rate limiting. Local use only.
