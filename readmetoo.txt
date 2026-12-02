for email to work in booking process,
First, must fill up the mail.py. the instruction are there to how the mail and password work

when everything met everything will work.

to test it out:

first, log in a real gamil account and create an account in log in page,
after that, your account will become stated as (student) default. 
then, choose a club(or create one using admin account).
you will be on pending, and only admin can accept if there's no officers yet(like pres,sec etc.)


second, log in to pre made admin account(can choose below for mock accounts, 
prefferably admin@edu.qcu.ph)

next, head out to the directory tab choose the one with a pending request,
approve it and edit, set the member to become president so that it would have access to booking.
once approved. log back in as your real gmail account(your created account that requested to be a member),
after logging in, you will see in lower left side bar, theres an indication that you are now an officer,
if so, proceed to booking a venue, choose what club(all are placeholder in the modal and not connected yet),
then choose date, add description, then submit.

after submitting, it will now be seen in all request waiting for admin to approve.

!!!NOTE: ADMIN MUST APPROVE THE REQUEST, MAKE SURE YOU LOG OUT FIRST AND MAKE SURE ITS ADMIN ACCOUNT FOR BOOKING TO WORK.!!!

if everything met. check the gmail and voila meron nang email sayo.

cd backend
source venv/Scripts/activate
python app.py


cd backend 
Python seed.py