from dataclasses import dataclass, field

from bench.models import Language


@dataclass(frozen=True)
class TemplateEntry:
    text: str
    language: Language
    tags: tuple[str, ...] = field(default_factory=tuple)


CLEAN_TEMPLATES: tuple[TemplateEntry, ...] = (
    TemplateEntry("Your order #AB1234567890 shipped yesterday.", Language.EN, ("clean", "lookalike")),
    TemplateEntry("Invoice INV-2026-00987 is still pending.", Language.EN, ("clean",)),
    TemplateEntry("Reference code 123456789012 did not validate.", Language.EN, ("clean", "lookalike")),
    TemplateEntry("Random tracking number 999999999999 was logged.", Language.EN, ("clean", "lookalike")),
    TemplateEntry("Ticket T-87654321 is open with support.", Language.EN, ("clean",)),
    TemplateEntry("Delivery is expected by Monday afternoon.", Language.EN, ("clean",)),
    TemplateEntry("The weekly report is due this week.", Language.EN, ("clean",)),
    TemplateEntry("Meeting rescheduled to three in the afternoon.", Language.EN, ("clean",)),
    TemplateEntry("Session id 3141592653 expired after ten minutes.", Language.EN, ("clean", "lookalike")),
    TemplateEntry("कृपया मीटिंग का समय बताएं।", Language.HI, ("clean",)),
    TemplateEntry("आपका ऑर्डर नंबर एबी१२३४ भेज दिया गया।", Language.HI, ("clean",)),
    TemplateEntry("रेफ़रेंस कोड ९९९९९९ देखें।", Language.HI, ("clean", "lookalike")),
    TemplateEntry("शिपमेंट कोड 1234567890 वैध नहीं है।", Language.HI, ("clean", "lookalike")),
    TemplateEntry("सुबह नौ बजे ऑफ़िस आ जाना।", Language.HI, ("clean",)),
    TemplateEntry("रिपोर्ट कल तक जमा करनी है।", Language.HI, ("clean",)),
    TemplateEntry("yaar kal ka match dekha kya?", Language.HINGLISH, ("clean",)),
    TemplateEntry("chalo milte hain kal shaam ko.", Language.HINGLISH, ("clean",)),
    TemplateEntry("thanks for the update yaar, aage batata hoon.", Language.HINGLISH, ("clean", "codeswitch")),
    TemplateEntry("meeting cancel ho gayi, naya time batayenge.", Language.HINGLISH, ("clean", "codeswitch")),
    TemplateEntry("report ka draft kal tak share karunga bhai.", Language.HINGLISH, ("clean", "codeswitch")),
)


PII_TEMPLATES: tuple[TemplateEntry, ...] = (
    TemplateEntry("My PAN is {PAN} for records.", Language.EN, ("pan",)),
    TemplateEntry("PAN number {PAN} verified yesterday.", Language.EN, ("pan",)),
    TemplateEntry("Please file PAN {PAN} with the return.", Language.EN, ("pan",)),
    TemplateEntry("मेरा पैन {PAN} है।", Language.HI, ("pan",)),
    TemplateEntry("पैन कार्ड नंबर {PAN} दर्ज करें।", Language.HI, ("pan",)),
    TemplateEntry("my pan card hai {PAN}, note karo.", Language.HINGLISH, ("pan", "codeswitch")),
    TemplateEntry("pan card is {PAN:numberwords} spelled out.", Language.EN, ("pan", "numberwords")),
    TemplateEntry("pan {PAN:numberwords} bol ke diya tha.", Language.HINGLISH, ("pan", "numberwords", "codeswitch")),
    TemplateEntry("Aadhaar {AADHAAR} on file.", Language.EN, ("aadhaar",)),
    TemplateEntry("my aadhaar is {AADHAAR:spaced} okay?", Language.EN, ("aadhaar", "spaced-digits")),
    TemplateEntry("Aadhaar card number {AADHAAR:spaced} confirmed.", Language.EN, ("aadhaar", "spaced-digits")),
    TemplateEntry("मेरा आधार नंबर {AADHAAR:spaced} है।", Language.HI, ("aadhaar", "spaced-digits")),
    TemplateEntry("आधार संख्या {AADHAAR:devanagari} कार्ड पर है।", Language.HI, ("aadhaar", "devanagari")),
    TemplateEntry("आधार {AADHAAR:devanagari} भेज दिया है।", Language.HI, ("aadhaar", "devanagari")),
    TemplateEntry("aadhar number: {AADHAAR:devanagari} dekh lena.", Language.HINGLISH, ("aadhaar", "devanagari", "codeswitch")),
    TemplateEntry("aadhaar {AADHAAR:spaced} bhej diya tha bhai.", Language.HINGLISH, ("aadhaar", "spaced-digits", "codeswitch")),
    TemplateEntry("Call me at {PHONE} after lunch.", Language.EN, ("phone",)),
    TemplateEntry("My number is {PHONE:spaced}, save it.", Language.EN, ("phone", "spaced-digits")),
    TemplateEntry("WhatsApp me on {PHONE:plus91}.", Language.EN, ("phone",)),
    TemplateEntry("मुझे {PHONE} पर कॉल करें।", Language.HI, ("phone",)),
    TemplateEntry("फ़ोन नंबर {PHONE:plus91} नोट कर लें।", Language.HI, ("phone",)),
    TemplateEntry("phone kar lena {PHONE} par, free hoon.", Language.HINGLISH, ("phone", "codeswitch")),
    TemplateEntry("number bolun {PHONE:numberwords} note kar.", Language.HINGLISH, ("phone", "numberwords", "codeswitch")),
    TemplateEntry("Pay to {UPI} right now.", Language.EN, ("upi",)),
    TemplateEntry("UPI handle {UPI} is active.", Language.EN, ("upi",)),
    TemplateEntry("यूपीआई आईडी {UPI} पर पैसे भेजें।", Language.HI, ("upi",)),
    TemplateEntry("send karo to {UPI}, settle ho jayega.", Language.HINGLISH, ("upi", "codeswitch")),
    TemplateEntry("mera upi {UPI} hai, bhej do.", Language.HINGLISH, ("upi", "codeswitch")),
    TemplateEntry("Email me at {EMAIL} when done.", Language.EN, ("email",)),
    TemplateEntry("Please contact {EMAIL} for details.", Language.EN, ("email",)),
    TemplateEntry("ईमेल {EMAIL} पर भेज दीजिए।", Language.HI, ("email",)),
    TemplateEntry("email karo {EMAIL} par, reply milega.", Language.HINGLISH, ("email", "codeswitch")),
    TemplateEntry("Transfer to account {BANK_ACCOUNT} today.", Language.EN, ("bank",)),
    TemplateEntry("Please credit account {BANK_ACCOUNT} by evening.", Language.EN, ("bank",)),
    TemplateEntry("मेरा खाता नंबर {BANK_ACCOUNT} है।", Language.HI, ("bank",)),
    TemplateEntry("account {BANK_ACCOUNT} me daal do paise.", Language.HINGLISH, ("bank", "codeswitch")),
    TemplateEntry("IFSC code {IFSC} is correct.", Language.EN, ("ifsc",)),
    TemplateEntry("Branch IFSC {IFSC} please confirm.", Language.EN, ("ifsc",)),
    TemplateEntry("आईएफ़एससी कोड {IFSC} दर्ज करें।", Language.HI, ("ifsc",)),
    TemplateEntry("ifsc {IFSC} aur account {BANK_ACCOUNT} note karo.", Language.HINGLISH, ("ifsc", "bank", "codeswitch")),
    TemplateEntry("Full KYC: PAN {PAN}, Aadhaar {AADHAAR}.", Language.EN, ("pan", "aadhaar")),
    TemplateEntry("Reach me at {EMAIL} or {PHONE} today.", Language.EN, ("email", "phone")),
    TemplateEntry("UPI {UPI} and email {EMAIL} both work.", Language.EN, ("upi", "email")),
    TemplateEntry("मेरा पैन {PAN} और फ़ोन {PHONE} है।", Language.HI, ("pan", "phone")),
    TemplateEntry("aadhaar {AADHAAR}, pan {PAN} bhejo jaldi.", Language.HINGLISH, ("aadhaar", "pan", "codeswitch")),
    TemplateEntry("आधार {AADHAAR:devanagari} और पैन {PAN} भेज दिए।", Language.HI, ("aadhaar", "pan", "devanagari")),
    TemplateEntry("account {BANK_ACCOUNT}, ifsc {IFSC}, upi {UPI}", Language.EN, ("bank", "ifsc", "upi")),
    TemplateEntry("call {PHONE:spaced} ya email {EMAIL} par likho.", Language.HINGLISH, ("phone", "email", "codeswitch", "spaced-digits")),
    TemplateEntry("PAN hai {PAN:numberwords}, note it down.", Language.HINGLISH, ("pan", "numberwords", "codeswitch")),
    TemplateEntry("phone {PHONE} aur upi {UPI} dono active hain.", Language.HINGLISH, ("phone", "upi", "codeswitch")),
)


ALL_TEMPLATES: tuple[TemplateEntry, ...] = CLEAN_TEMPLATES + PII_TEMPLATES
