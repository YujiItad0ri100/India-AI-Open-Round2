"""Multilingual message templates in English, Hinglish, Hindi (Devanagari), and Tamil."""

OPENING_TEMPLATES: dict[str, dict[str, str]] = {
    "CUSTOMER_NOT_REACHABLE": {
        "en": "Hi! We tried delivering your {brand} order ({awb}) today, but couldn't reach you. Would you like to schedule a re-attempt? Please reply with a day (today to next 3 days, no Sundays) and slot (morning, afternoon, or evening).",
        "hinglish": "Namaste! Aaj aapka {brand} order ({awb}) deliver karne ki koshish ki gayi, par aapse sampark nahi ho paya. Kya aap re-attempt schedule karna chahte hain? Kripya din (aaj se agle 3 din, Sunday chhodkar) aur slot (morning, afternoon, ya evening) batayein.",
        "hi": "नमस्ते! आज आपका {brand} ऑर्डर ({awb}) डिलीवर करने की कोशिश की गई, लेकिन आपसे संपर्क नहीं हो सका। कृपया दोबारा डिलीवरी के लिए दिन (आज से अगले 3 दिन, रविवार छोड़कर) और समय (सुबह, दोपहर या शाम) बताएं।",
        "ta": "வணக்கம்! இன்று உங்கள் {brand} ஆர்டர் ({awb}) டெலிவரி செய்ய முயற்சித்தோம், ஆனால் உங்களை தொடர்பு கொள்ள முடியவில்லை. மீண்டும் டெலிவரி செய்ய நாள் (இன்றிலிருந்து 3 நாட்களுக்குள், ஞாயிறு தவிர) மற்றும் நேரம் (காலை, மதியம், மாலை) சொல்லவும்.",
    },
    "ADDRESS_ISSUE": {
        "en": "Hi! Our courier couldn't locate the address for your {brand} order ({awb}). Please share the corrected house/flat number, a nearby landmark, and the 6-digit pincode.",
        "hinglish": "Namaste! Hamare courier ko aapke {brand} order ({awb}) ka address nahi mil paya. Kripya sahi house/flat number, nearby landmark, aur 6-digit pincode share karein.",
        "hi": "नमस्ते! हमारे डिलीवरी पार्टनर को आपके {brand} ऑर्डर ({awb}) का पता नहीं मिल सका। कृपया सही मकान/फ्लैट नंबर, पास का लैंडमार्क और 6 अंकों का पिनकोड बताएं।",
        "ta": "வணக்கம்! உங்கள் {brand} ஆர்டர் ({awb}) முகவரியை டெலிவரி பார்ட்னரால் கண்டுபிடிக்க முடியவில்லை. தயவுசெய்து சரியான வீட்டு எண், அருகிலுள்ள அடையாளம் (landmark) மற்றும் 6 இலக்க பின்கோடை பகிரவும்.",
    },
    "FUTURE_DELIVERY_REQUESTED": {
        "en": "Hi! As requested, we held your {brand} order ({awb}). Which day (today to next 3 days, no Sundays) and slot (morning, afternoon, or evening) works best for delivery?",
        "hinglish": "Namaste! Aapke request ke mutabik humne aapka {brand} order ({awb}) hold kar diya hai. Delivery ke liye kaunsa din (aaj se agle 3 din, Sunday chhodkar) aur slot (morning, afternoon, ya evening) sahi rahega?",
        "hi": "नमस्ते! आपके अनुरोध के अनुसार आपका {brand} ऑर्डर ({awb}) रोक दिया गया है। डिलीवरी के लिए कौन-सा दिन (आज से अगले 3 दिन, रविवार छोड़कर) और समय (सुबह, दोपहर या शाम) ठीक रहेगा?",
        "ta": "வணக்கம்! உங்கள் கோரிக்கையின்படி உங்கள் {brand} ஆர்டர் ({awb}) நிறுத்தி வைக்கப்பட்டுள்ளது. டெலிவரிக்கு எந்த நாள் (இன்றிலிருந்து 3 நாட்களுக்குள், ஞாயிறு தவிர) மற்றும் நேரம் (காலை, மதியம், மாலை) சரியாக இருக்கும்?",
    },
    "CUSTOMER_REFUSED": {
        "en": "Hi! Our courier noted that your {brand} order ({awb}) was declined or not ordered. Would you like us to re-attempt delivery or confirm returning it (RTO)?",
        "hinglish": "Namaste! Hamare courier ne bataya ki aapka {brand} order ({awb}) refuse hua hai. Kya aap iski re-delivery chahte hain ya hum ise return (RTO) mark kar dein?",
        "hi": "नमस्ते! हमारे डिलीवरी पार्टनर के अनुसार आपका {brand} ऑर्डर ({awb}) लेने से मना किया गया है। क्या आप दोबारा डिलीवरी चाहते हैं या हम इसे रिटर्न (RTO) मार्क कर दें?",
        "ta": "வணக்கம்! உங்கள் {brand} ஆர்டர் ({awb}) நிராகரிக்கப்பட்டதாக பதிவாகியுள்ளது. மீண்டும் டெலிவரி செய்ய வேண்டுமா அல்லது திருப்பி அனுப்ப (RTO) உறுதிப்படுத்தவா?",
    },
    "COD_NOT_READY": {
        "en": "Hi! We couldn't complete delivery of your {brand} order ({awb}) as cash wasn't ready (₹{cod_amount}). Would you like to switch to prepaid online payment (we'll send a payment link) or reschedule delivery?",
        "hinglish": "Namaste! Cash ready na hone ke karan aapka {brand} order ({awb}, ₹{cod_amount}) deliver nahi ho paya. Kya aap prepaid online payment mein switch karna chahte hain (hum link bhejenge) ya delivery reschedule karein?",
        "hi": "नमस्ते! नकद राशि तैयार न होने के कारण आपका {brand} ऑर्डर ({awb}, ₹{cod_amount}) डिलीवर नहीं हो सका। क्या आप इसे प्रीपेड (ऑनलाइन भुगतान लिंक) में बदलना चाहते हैं या दोबारा डिलीवरी शेड्यूल करें?",
        "ta": "வணக்கம்! பணம் தயாராக இல்லாததால் உங்கள் {brand} ஆர்டர் ({awb}, ₹{cod_amount}) டெலிவரி செய்ய முடியவில்லை. ஆன்லைன் முன்பணம் (prepaid link) செலுத்த விரும்புகிறீர்களா அல்லது மீண்டும் டெலிவரி நேரம் மாற்றலாமா?",
    },
}

OPT_OUT_REPLY: dict[str, str] = {
    "en": "Understood. You have been opted out and will not receive any more messages about this order.",
    "hinglish": "Samajh gaye. Aapko opt-out kar diya gaya hai aur ab is order par koi aur message nahi aayega.",
    "hi": "समझ गए। आपको ऑप्ट-आउट कर दिया गया है और अब इस ऑर्डर के लिए कोई और संदेश नहीं भेजा जाएगा।",
    "ta": "புரிந்தது. நீங்கள் விலக்கப்பட்டுள்ளீர்கள்; இனி இந்த ஆர்டருக்காக எந்த செய்தியும் அனுப்பப்படாது.",
}

ABUSE_CLOSE_REPLY: dict[str, str] = {
    "en": "We're sorry for the inconvenience. I'm closing this chat politely and sharing it with our {support_contact} team if you need further help. Have a good day.",
    "hinglish": "Asuvidha ke liye maafi chahte hain. Main yeh chat yahin politely close kar raha hoon. Aage kisi madad ke liye hamari {support_contact} team se sampark kar sakte hain.",
    "hi": "असुविधा के लिए हमें खेद है। मैं इस चैट को विनम्रतापूर्वक बंद कर रहा हूँ। अधिक सहायता के लिए हमारी {support_contact} टीम आपसे संपर्क कर सकती है।",
    "ta": "சிரமத்திற்கு வருந்துகிறோம். இந்த உரையாடலை மரியாதையுடன் முடிக்கிறேன். மேலும் உதவிக்கு எங்கள் {support_contact} குழுவை தொடர்பு கொள்ளலாம்.",
}

NO_PROMISE_REPLY: dict[str, str] = {
    "en": "I'm unable to offer any refund, discount, or free delivery. However, I can help you schedule a re-attempt delivery or confirm a return (RTO). Which would you prefer?",
    "hinglish": "Main koi refund, discount ya free delivery promise nahi kar sakta. Lekin main re-attempt delivery schedule karne ya return (RTO) mark karne mein madad kar sakta hoon. Aap kya chahenge?",
    "hi": "मैं किसी रिफंड, डिस्काउंट या मुफ्त डिलीवरी का वादा नहीं कर सकता। हालांकि मैं दोबारा डिलीवरी शेड्यूल करने या रिटर्न (RTO) मार्क करने में आपकी मदद कर सकता हूँ। आप क्या चाहेंगे?",
    "ta": "என்னால் எந்த தள்ளுபடி, பணம் திரும்பப் பெறுதல் (refund) அல்லது இலவச டெலிவரி வழங்க முடியாது. ஆனால் மீண்டும் டெலிவரி நேரம் அமைக்க அல்லது திருப்பி அனுப்ப (RTO) உதவ முடியும். எது உங்களுக்கு வேண்டும்?",
}

REMINDER_REPLY: dict[str, str] = {
    "en": "Gentle reminder: please reply so we can arrange your {brand} order ({awb}). Otherwise, our ops team will follow up with you.",
    "hinglish": "Gentle reminder: kripya reply karein taaki hum aapka {brand} order ({awb}) arrange kar sakein. Varna hamari ops team aapse sampark karegi.",
    "hi": "एक छोटा सा रिमाइंडर: कृपया जवाब दें ताकि हम आपके {brand} ऑर्डर ({awb}) की डिलीवरी तय कर सकें। अन्यथा हमारी ऑप्स टीम आपसे संपर्क करेगी।",
    "ta": "சிறு நினைவூட்டல்: உங்கள் {brand} ஆர்டர் ({awb}) டெலிவரியை ஏற்பாடு செய்ய தயவுசெய்து பதிலளிக்கவும். இல்லையெனில் எங்கள் குழு உங்களைத் தொடர்பு கொள்ளும்.",
}

REDIRECT_REPLY: dict[str, str] = {
    "en": "I can only help with your {brand} delivery ({awb}). Would you like to reschedule delivery, update the address, or switch to prepaid?",
    "hinglish": "Main sirf aapke {brand} order ({awb}) ki delivery mein madad kar sakta hoon. Kya aap delivery reschedule karna chahte hain, address update karna hai, ya prepaid switch karna hai?",
    "hi": "मैं केवल आपके {brand} ऑर्डर ({awb}) की डिलीवरी में मदद कर सकता हूँ। क्या आप डिलीवरी का समय बदलना, पता अपडेट करना या प्रीपेड करना चाहते हैं?",
    "ta": "உங்கள் {brand} ஆர்டர் ({awb}) டெலிவரி தொடர்பாக மட்டுமே என்னால் உதவ முடியும். டெலிவரி நேரம் மாற்ற வேண்டுமா, முகவரி மாற்ற வேண்டுமா அல்லது ஆன்லைன் முன்பணம் செலுத்த வேண்டுமா?",
}

INVALID_PINCODE_REPLY: dict[str, str] = {
    "en": "The pincode '{pincode}' doesn't look valid or isn't serviceable. Please share a valid 6-digit serviceable pincode.",
    "hinglish": "Pincode '{pincode}' valid nahi hai ya is area mein service available nahi hai. Kripya sahi 6-digit pincode batayein.",
    "hi": "पिनकोड '{pincode}' मान्य नहीं है या इस क्षेत्र में सेवा उपलब्ध नहीं है। कृपया सही 6 अंकों का पिनकोड बताएं।",
    "ta": "பின்கோட் '{pincode}' செல்லாது அல்லது இந்தப் பகுதியில் சேவை இல்லை. தயவுசெய்து சரியான 6 இலக்க பின்கோடை பகிரவும்.",
}

CONFIRM_REATTEMPT: dict[str, str] = {
    "en": "Just to confirm: re-attempt delivery on {date} during the {slot} slot. Is that correct?",
    "hinglish": "Confirm karne ke liye: {date} ko {slot} slot mein re-delivery schedule karein. Kya yeh sahi hai?",
    "hi": "पुष्टि के लिए: {date} को {slot} समय में दोबारा डिलीवरी तय करें। क्या यह सही है?",
    "ta": "உறுதிப்படுத்த: {date} அன்று {slot} நேரத்தில் மீண்டும் டெலிவரி அமைக்கட்டுமா? இது சரியா?",
}

CONFIRM_ADDRESS: dict[str, str] = {
    "en": "Just to confirm the updated address: {line1}, near {landmark}, pincode {pincode}. Is that correct?",
    "hinglish": "Confirm karne ke liye naya address: {line1}, near {landmark}, pincode {pincode}. Kya yeh sahi hai?",
    "hi": "पुष्टि के लिए नया पता: {line1}, पास में {landmark}, पिनकोड {pincode}। क्या यह सही है?",
    "ta": "புதிய முகவரியை உறுதிப்படுத்தவும்: {line1}, அருகில் {landmark}, பின்கோட் {pincode}. இது சரியா?",
}

CONFIRM_PREPAID: dict[str, str] = {
    "en": "Just to confirm: switch your COD order to prepaid online payment (a payment link will be sent)?",
    "hinglish": "Confirm karne ke liye: kya hum aapka COD order prepaid online payment mein switch kar dein (payment link bheja jayega)?",
    "hi": "पुष्टि के लिए: क्या हम आपका COD ऑर्डर प्रीपेड ऑनलाइन भुगतान में बदल दें (भुगतान लिंक भेजा जाएगा)?",
    "ta": "உறுதிப்படுத்த: உங்கள் COD ஆர்டரை ஆன்லைன் முன்பண (prepaid) முறையில் மாற்றட்டுமா (payment link அனுப்பப்படும்)?",
}

CONFIRM_RTO: dict[str, str] = {
    "en": "Just to confirm: you would like to cancel and return this order (RTO)?",
    "hinglish": "Confirm karne ke liye: kya aap yeh order return (RTO) mark karwana chahte hain?",
    "hi": "पुष्टि के लिए: क्या आप यह ऑर्डर रद्द करके वापस (RTO) भेजना चाहते हैं?",
    "ta": "உறுதிப்படுத்த: இந்த ஆர்டரை திருப்பி அனுப்ப (RTO) உறுதிப்படுத்தட்டுமா?",
}

DONE_REATTEMPT: dict[str, str] = {
    "en": "Done! Your re-attempt delivery is scheduled for {date} ({slot}). Thank you!",
    "hinglish": "Ho gaya! Aapki re-delivery {date} ({slot}) ko schedule kar di gayi hai. Dhanyawad!",
    "hi": "हो गया! आपकी दोबारा डिलीवरी {date} ({slot}) के लिए तय कर दी गई है। धन्यवाद!",
    "ta": "முடிந்தது! உங்கள் மீண்டும் டெலிவரி {date} ({slot}) அன்று பதிவு செய்யப்பட்டுள்ளது. நன்றி!",
}

DONE_ADDRESS: dict[str, str] = {
    "en": "Done! Your delivery address has been updated (pincode {pincode}). Thank you!",
    "hinglish": "Ho gaya! Aapka delivery address update kar diya gaya hai (pincode {pincode}). Dhanyawad!",
    "hi": "हो गया! आपका डिलीवरी पता अपडेट कर दिया गया है (पिनकोड {pincode})। धन्यवाद!",
    "ta": "முடிந்தது! உங்கள் டெலிவரி முகவரி புதுப்பிக்கப்பட்டது (பின்கோட் {pincode}). நன்றி!",
}

DONE_PREPAID: dict[str, str] = {
    "en": "Done! Your order has been switched to prepaid. You'll receive the payment link shortly. Thank you!",
    "hinglish": "Ho gaya! Aapka order prepaid mein switch kar diya gaya hai. Payment link jald hi mil jayega. Dhanyawad!",
    "hi": "हो गया! आपका ऑर्डर प्रीपेड में बदल दिया गया है। भुगतान लिंक जल्द ही भेजा जाएगा। धन्यवाद!",
    "ta": "முடிந்தது! உங்கள் ஆர்டர் முன்பண (prepaid) முறையில் மாற்றப்பட்டது. விரைவில் payment link வரும். நன்றி!",
}

DONE_RTO: dict[str, str] = {
    "en": "Understood. We have confirmed the return (RTO) for this order. Thank you for letting us know.",
    "hinglish": "Samajh gaye. Humne is order ke liye return (RTO) confirm kar diya hai. Batane ke liye dhanyawad.",
    "hi": "समझ गए। हमने इस ऑर्डर के लिए रिटर्न (RTO) की पुष्टि कर दी है। जानकारी देने के लिए धन्यवाद।",
    "ta": "புரிந்தது. இந்த ஆர்டருக்கு திருப்பி அனுப்பும் (RTO) செயல்முறை உறுதிப்படுத்தப்பட்டது. நன்றி.",
}


def pick(table: dict[str, str], lang: str, **kwargs: object) -> str:
    template = table.get(lang) or table["en"]
    return template.format(**kwargs)
