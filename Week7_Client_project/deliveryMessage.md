# Delivery Message

## Package into a clean folder
 project-delivery/
  report_automation/
    run.py            # Start the automation
    requirements.txt
    .env.example      # Template -- they fill in their own values
    README.md         # Setup guide
    logs/             # Empty folder -- logs go here when it runs
  walkthrough.mp4     # Your screen recording
  invoice.pdf         # Payment invoice

  # Q & A
What if it stops working? Check automation.log for the error, then run python run.py to restart it. WhatsApp me if stuck.

Can I add more people to the email list? Yes. Open config.py and add their email to the RECIPIENTS list.

Will it work if I change the Google Sheet?	Only if the column names stay the same. Tell me before you rename any columns.

What does it cost to run?	Nothing: it only uses free services. No ongoing fees.

What if I change laptops?	Copy the folder to the new laptop, reinstall requirements.txt, and set up a new .env file. I can help with this.


# Send the invoice with delivery note
Invoice #001: Sep 2026
From: Eric Amerix, Nairobi
To: Otieno Wholesale Supplies

Weekly Sales Report Automation	KES 18,000
Total Due	KES 18,000

Pay via: M-Pesa Till No. XXXXX or Bank Transfer
Due: On receipt

