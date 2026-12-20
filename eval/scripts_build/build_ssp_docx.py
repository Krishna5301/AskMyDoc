"""Builds docs/uk_statutory_sick_pay_guide.docx from the GOV.UK SSP guide text
(retrieved 20 Dec 2026, Open Government Licence v3.0). Hyperlinks removed."""
from docx import Document
d = Document()
d.add_heading("Statutory Sick Pay (SSP) — UK guide (evaluation document)", 0)
d.add_paragraph("Source: GOV.UK, “Statutory Sick Pay (SSP)” guide (www.gov.uk/statutory-sick-pay), retrieved 20 December 2026. Contains public sector information licensed under the Open Government Licence v3.0. Hyperlinks removed.")
S = [
("h1","Overview"),
("p","You can get up to £123.25 per week Statutory Sick Pay (SSP) if you’re too ill to work. It’s paid by your employer for up to 28 weeks."),
("p","You cannot get less than the statutory amount. You can get more if your company has a sick pay scheme (or ‘occupational scheme’) - check your employment contract."),
("p","There are different sick pay rules for agricultural workers."),
("p","There’s a separate guide on Statutory Sick Pay if you’re an employer."),
("h1","What you’ll get"),
("p","If you’re eligible, you can get £123.25 a week Statutory Sick Pay (SSP) or 80% of your normal weekly earnings - whichever is lower. It’s paid for up to 28 weeks."),
("p","You’ll be paid SSP for all the full days you’re off sick that you normally would have worked."),
("p","Your employer will use your average weekly earnings over an 8-week period to work out much you get. You still qualify if you started your job recently and have not yet received 8 weeks’ pay. Ask your employer to find out more."),
("h2","How you’re paid"),
("p","SSP is paid by your employer in the same way as your normal wages, for example weekly or monthly."),
("p","If you have more than one job, you may get SSP from each employer."),
("p","Tax and National Insurance will be deducted."),
("p","If you think you’re not getting the right amount of SSP, talk to your employer. If you’re still not happy, contact the HM Revenue and Customs (HMRC) enquiry line."),
("h1","Eligibility"),
("p","To qualify for Statutory Sick Pay (SSP) you must:"),
("b","be classed as an employee"),("b","have done some work for your employer"),("b","have been ill for at least one full working day"),
("p","Agency workers may be entitled to Statutory Sick Pay."),
("h2","Telling your employer"),
("p","You must usually tell your employer you’re unable to work before the deadline they set (or within 7 days if they have not set one)."),
("p","You could lose some of your SSP if you do not tell your employer in time."),
("h2","Exceptions"),
("p","You will not qualify if you:"),
("b","have received the maximum amount of SSP (28 weeks)"),("b","are getting Statutory Maternity Pay"),
("h3","Linked periods of sickness"),
("p","If you have regular periods of sickness, they may count as ‘linked’. To be linked, the periods must:"),
("b","last more than one full working day"),("b","be 8 weeks or less apart"),
("p","You’re no longer eligible for SSP if you have a continuous series of linked periods that lasts more than 3 years."),
("h2","Fit notes and asking for proof"),
("p","You must give your employer a fit note if you’re off work for more than 7 days in a row (including non-working days)."),
("p","You can get a fit note (sometimes called a sick note) from the following healthcare professionals:"),
("b","GP or hospital doctor"),("b","registered nurse"),("b","occupational therapist"),("b","pharmacist"),("b","physiotherapist"),
("p","The note can be printed or digital."),
("h3","Other proof of sickness"),
("p","If your employer agrees, you can give them another appropriate form of evidence instead of a fit note, such as:"),
("b","an Allied Health Professional (AHP) Health and Work Report from a physiotherapist or occupational therapist, for example"),
("b","a plan to support a return to work"),
("h2","If you’re not eligible or your SSP ends"),
("p","You may be able to apply for Universal Credit or Employment and Support Allowance (ESA). You can use form SSP1 to support your application."),
("p","If your SSP is ending, your employer must send you form SSP1 either:"),
("b","within 7 days of your SSP ending, if it ends unexpectedly while you’re still sick"),
("b","on or before the beginning of the 23rd week, if your SSP is expected to end before your sickness does"),
("p","If you do not qualify for SSP, your employer must send you form SSP1 within 7 days of your first day off sick."),
("h1","How to claim"),
("p","To claim Statutory Sick Pay (SSP), tell your employer by the deadline."),
("p","Check with your employer how you should tell them. If your employer needs something in writing, you can use form SC2."),
("h2","If you’re unhappy with a decision"),
("p","Talk to your employer if you think:"),
("b","their decision not to pay you SSP is wrong"),("b","you’re not getting the right amount of SSP"),
("p","You can ask them for a reason."),
("p","If this does not resolve the problem, contact the HMRC Statutory Payment Disputes Team."),
]
for kind, text in S:
    if kind == "h1": d.add_heading(text, 1)
    elif kind == "h2": d.add_heading(text, 2)
    elif kind == "h3": d.add_heading(text, 3)
    elif kind == "b": d.add_paragraph(text, style="List Bullet")
    else: d.add_paragraph(text)
from pathlib import Path
d.save(Path(__file__).resolve().parent.parent / "docs" / "uk_statutory_sick_pay_guide.docx")
print("saved")
