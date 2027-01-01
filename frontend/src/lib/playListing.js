// Google Play store listing text (Round 48). Short description must stay <= 80 characters, full <= 4000.
export const LISTING = {
  en: {
    title: "EASYTALLY BOOKS",
    short: "GST billing, accounting & ERP for Indian businesses. Invoices, GSTR, E-Way Bill.",
    full: `EASYTALLY BOOKS is complete accounting, GST and ERP software made for Indian businesses. Create GST invoices on your phone, keep your books up to date and get your returns ready in minutes. A product of Hannusoft Private Limited.

WHY BUSINESSES CHOOSE EASYTALLY BOOKS
• Tally-style vouchers: Sales, Purchase, Receipt, Payment, Contra, Journal, Debit and Credit Notes
• GST invoices with automatic CGST, SGST and IGST, HSN/SAC and place of supply
• GSTR-1 and GSTR-3B summaries, GST reconciliation and E-Way Bill
• Final Accounts: Trial Balance, Profit & Loss and Balance Sheet, ready any day
• Day Book, Cash Book, Bank Book, ledgers, receivables and payables
• Inventory and stock summary, purchase and sales registers
• TDS, advance tax, ITR data and ROC due-date reminders
• Bank statement upload and matching, loan and EMI tracker
• Share invoices on WhatsApp and email, collect payments by UPI QR

BUILT FOR YOUR INDUSTRY
Retail and shops, wholesalers and distributors, manufacturing, construction and contractors, service agencies, hospitals and clinics, pharmacies, colleges and institutes, hotels and restaurants, event management. Each industry gets the screens it needs, such as POS billing, student fees, patient billing, project costing or labour.

FOR CAs AND ACCOUNTANTS
Manage many client businesses from one login, with audit schedules, 26AS reconciliation, UDIN register and GSTR-9 help.

SAFE AND RELIABLE
• Your data is stored securely in the cloud and backed up
• Role-based users with approvals and a full audit log
• Financial year locking and year-end closing
• Works on phone, tablet and computer with the same login

SIMPLE PRICING
Start with a 30-day free trial with all features. Plans are annual and low cost, and you can pay by UPI, bank transfer or card.

Need help? Write to support@hannusoft.com. We are happy to help you set up your books.`,
  },
  hi: {
    title: "EASYTALLY BOOKS",
    short: "भारतीय व्यापार के लिए GST बिलिंग, अकाउंटिंग और ERP. इनवॉइस, GSTR, ई-वे बिल.",
    full: `EASYTALLY BOOKS भारतीय व्यापारियों के लिए बना पूरा अकाउंटिंग, GST और ERP सॉफ़्टवेयर है। अपने फ़ोन से GST इनवॉइस बनाइए, अपने खाते अपडेट रखिए और कुछ ही मिनटों में रिटर्न तैयार कीजिए। Hannusoft Private Limited का उत्पाद।

व्यापारी EASYTALLY BOOKS क्यों चुनते हैं
• Tally जैसे वाउचर: सेल्स, परचेज़, रसीद, पेमेंट, कॉन्ट्रा, जर्नल, डेबिट और क्रेडिट नोट
• अपने आप CGST, SGST और IGST के साथ GST इनवॉइस, HSN/SAC और प्लेस ऑफ़ सप्लाई
• GSTR-1 और GSTR-3B सारांश, GST मिलान और ई-वे बिल
• फ़ाइनल अकाउंट्स: ट्रायल बैलेंस, लाभ-हानि खाता और बैलेंस शीट, किसी भी दिन तैयार
• डे बुक, कैश बुक, बैंक बुक, लेजर, लेनदारी और देनदारी
• स्टॉक और इन्वेंटरी, परचेज़ और सेल्स रजिस्टर
• TDS, एडवांस टैक्स, ITR डेटा और ROC की तारीखों के रिमाइंडर
• बैंक स्टेटमेंट अपलोड और मिलान, लोन और EMI ट्रैकर
• इनवॉइस WhatsApp और ईमेल पर भेजें, UPI QR से पेमेंट लें

आपके उद्योग के लिए
रिटेल दुकानें, होलसेलर और डिस्ट्रीब्यूटर, मैन्युफ़ैक्चरिंग, कंस्ट्रक्शन और ठेकेदार, सर्विस एजेंसी, अस्पताल और क्लिनिक, फ़ार्मेसी, कॉलेज और संस्थान, होटल और रेस्टोरेंट, इवेंट मैनेजमेंट। हर उद्योग को उसकी ज़रूरत की स्क्रीन मिलती है, जैसे POS बिलिंग, छात्र फ़ीस, मरीज़ बिलिंग, प्रोजेक्ट कॉस्टिंग या लेबर।

CA और अकाउंटेंट के लिए
एक लॉगिन से कई क्लाइंट का काम संभालिए: ऑडिट शेड्यूल, 26AS मिलान, UDIN रजिस्टर और GSTR-9 सहायता।

सुरक्षित और भरोसेमंद
• आपका डेटा क्लाउड में सुरक्षित और बैकअप के साथ
• यूज़र की भूमिकाएँ, अप्रूवल और पूरा ऑडिट लॉग
• वित्तीय वर्ष लॉक और साल के अंत की क्लोज़िंग
• एक ही लॉगिन से फ़ोन, टैबलेट और कंप्यूटर पर

आसान कीमत
सभी सुविधाओं के साथ 30 दिन का मुफ़्त ट्रायल। सालाना प्लान कम कीमत पर, UPI, बैंक ट्रांसफ़र या कार्ड से भुगतान।

मदद चाहिए? support@hannusoft.com पर लिखें। हम आपके खाते सेट करने में खुशी से मदद करेंगे।`,
  },
};

export const ASSETS = [
  { label: "App icon 512 x 512", href: "/play/icon-512.png" },
  { label: "Feature graphic 1024 x 500", href: "/play/feature-graphic-1024x500.png" },
  ...["1-dashboard", "2-new-invoice", "3-sales-voucher", "4-gstr1", "5-gstr3b", "6-profit-loss"].map((n) => ({ label: `Phone screenshot ${n}`, href: `/play/screenshots/${n}.jpg`, shot: true })),
];

export const STEPS = [
  ["Pick the developer account", "Create a Google Play developer account at play.google.com/console (one-time USD 25). An organisation account needs a D-U-N-S number for Hannusoft Private Limited; a personal account needs 12 testers for 14 days of closed testing before production."],
  ["Make the app file (AAB) with PWABuilder", "Open pwabuilder.com, enter https://hannusoft.com and click Package for stores > Android. **Set the Android \"Package ID\" to exactly com.hannusoft.easytallybooks** (Play Console rejects any other ID with \"needs package name com.hannusoft.easytallybooks\"). App name EASYTALLY BOOKS, Launcher name EasyTally, Host hannusoft.com, Start URL /login?source=app, theme #064e3b, background #ffffff. For the very first build keep 'Signing key: New' and download the zip. **Keep the downloaded zip (signing.keystore, signing-key-info.txt with the alias and passwords) safe for ever, with a backup copy: every future update must be signed with this same key.**"],
  ["Create the app in Play Console", "Create app > name EASYTALLY BOOKS, default language English (India), App, Free. Under Release > Testing > Closed testing (or Internal testing), create a release and upload the .aab file from the zip. Accept Play App Signing."],
  ["Wrong signing key? (every update uses the SAME key)", "**Every future AAB must be signed with the SAME upload key.** In PWABuilder choose Signing key > **\"Use mine\"** and upload the saved signing.keystore with the same key alias, key password and store password from signing-key-info.txt. If Play Console says the AAB is signed with the wrong key, rebuild it this way. **If the key is lost:** in Play Console open Test and release > App integrity > App signing > **\"Request upload key reset\"**, make a new key in PWABuilder (Signing key: New), then create the certificate with: keytool -export -rfc -keystore signing.keystore -alias <alias> -file upload_certificate.pem and upload upload_certificate.pem in that request. Google usually approves it in 1 to 2 days; after that use the new key with \"Use mine\" every time."],
  ["Copy the SHA-256 fingerprint here", "In Play Console open Test and release > App integrity > App signing. Copy the 'SHA-256 certificate fingerprint' of the App signing key certificate (and the Upload key one too) and paste them into 'Signing fingerprints' on this page. Save, then Redeploy so https://hannusoft.com/.well-known/assetlinks.json carries them. Without this the app shows a browser address bar."],
  ["Fill in the store listing", "Main store listing: use the app name, short and full description below (add the Hindi translation under Translations), upload the 512 icon, the 1024 x 500 feature graphic and the phone screenshots from this page. Category: Business. Contact email support@hannusoft.com, website https://hannusoft.com."],
  ["App content", "Privacy policy URL: https://hannusoft.com/privacy. Account deletion URL: https://hannusoft.com/delete-account. Ads: No. Content rating: fill the questionnaire (business app, no violence, no user-to-user chat) to get 'Everyone'. Target audience: 18+. Data safety: collects name, email, phone, business and financial records for app functionality and account management; encrypted in transit; users can request deletion; not shared or sold."],
  ["App access for reviewers", "Choose 'All or some functionality is restricted' and give a demo login (for example a demo business account email and password made for Google reviewers) with the note: open the app, sign in, the dashboard shows sample data."],
  ["Closed testing, then production", "Add testers' emails to the closed test, share the opt-in link and let them install from Play. When it works (and for a personal account after 12 testers for 14 days), go to Production > Create release, promote the same build and send for review. Review usually takes 1 to 7 days."],
  ["Updates", "Every Redeploy of hannusoft.com updates the Play app automatically. You only upload a new AAB if the app name, icon, package or Android settings change (use the same signing key and raise the version code)."],
];
