"""Static lists for companies and vehicle brands/models used across the API."""

COMPANIES: list[dict] = [
    {"name": "HCLTech", "domains": ["hcltech.com", "hcl.com"]},
    {"name": "Infosys", "domains": ["infosys.com"]},
    {"name": "Tech Mahindra", "domains": ["techmahindra.com"]},
    {"name": "EY", "domains": ["ey.com", "in.ey.com"]},
    {"name": "TCS", "domains": ["tcs.com"]},
    {"name": "Wipro", "domains": ["wipro.com"]},
    {"name": "Accenture", "domains": ["accenture.com"]},
    {"name": "Cognizant", "domains": ["cognizant.com"]},
    {"name": "Capgemini", "domains": ["capgemini.com"]},
    {"name": "Deloitte", "domains": ["deloitte.com"]},
    {"name": "KPMG", "domains": ["kpmg.com"]},
    {"name": "PwC", "domains": ["pwc.com", "in.pwc.com"]},
    {"name": "IBM", "domains": ["ibm.com"]},
    {"name": "Google", "domains": ["google.com"]},
    {"name": "Microsoft", "domains": ["microsoft.com"]},
    {"name": "Amazon", "domains": ["amazon.com", "amazon.in"]},
    {"name": "Adobe", "domains": ["adobe.com"]},
    {"name": "Genpact", "domains": ["genpact.com"]},
    {"name": "NTT DATA", "domains": ["nttdata.com"]},
    {"name": "DXC Technology", "domains": ["dxc.com"]},
    {"name": "HDFC Bank", "domains": ["hdfcbank.com"]},
    {"name": "ICICI Bank", "domains": ["icicibank.com"]},
    {"name": "Samsung", "domains": ["samsung.com"]},
    {"name": "Samsung R&D Institute", "domains": ["samsung.com"]},
    {"name": "Bharti Airtel", "domains": ["airtel.in", "airtel.com"]},
    {"name": "Reliance Jio", "domains": ["jio.com", "ril.com"]},
    {"name": "Flipkart", "domains": ["flipkart.com"]},
    {"name": "Paytm", "domains": ["paytm.com", "paytm.in"]},
    {"name": "Zomato", "domains": ["zomato.com"]},
    {"name": "Swiggy", "domains": ["swiggy.in", "swiggy.com"]},
    {"name": "MakeMyTrip", "domains": ["makemytrip.com"]},
    {"name": "Nagarro", "domains": ["nagarro.com"]},
    {"name": "Persistent Systems", "domains": ["persistent.com"]},
    {"name": "LTIMindtree", "domains": ["ltimindtree.com"]},
    {"name": "Mphasis", "domains": ["mphasis.com"]},
    {"name": "Oracle", "domains": ["oracle.com"]},
    {"name": "SAP", "domains": ["sap.com"]},
    {"name": "Salesforce", "domains": ["salesforce.com"]},
    {"name": "Cisco", "domains": ["cisco.com"]},
    {"name": "Qualcomm", "domains": ["qualcomm.com"]},
    {"name": "NVIDIA", "domains": ["nvidia.com"]},
    {"name": "PayU", "domains": ["payu.in", "payu.com"]},
    {"name": "Policybazaar", "domains": ["policybazaar.com"]},
    {"name": "Nykaa", "domains": ["nykaa.com"]},
    {"name": "Ola", "domains": ["olacabs.com", "olaelectric.com"]},
    {"name": "Uber", "domains": ["uber.com"]},
    {"name": "Hero MotoCorp", "domains": ["heromotocorp.com"]},
    {"name": "TVS Motor", "domains": ["tvsmotor.com"]},
    {"name": "Bajaj Auto", "domains": ["bajajauto.com"]},
    {"name": "Maruti Suzuki", "domains": ["marutisuzuki.com"]},
    {"name": "Tata Motors", "domains": ["tatamotors.com"]},
]

COMPANY_BY_NAME = {company["name"].casefold(): company for company in COMPANIES}

VEHICLE_BRANDS: dict[str, dict[str, list[str]]] = {
    "two_wheeler": {
        "Honda": ["Activa 6G", "Activa 125", "Dio", "Shine 125", "SP 125", "Unicorn", "Hornet 2.0", "CB350"],
        "TVS": ["Jupiter", "Ntorq 125", "Raider 125", "Apache RTR 160", "Apache RTR 200", "iQube", "Scooty Pep+"],
        "Hero": ["Splendor Plus", "HF Deluxe", "Passion Pro", "Glamour", "Xoom 110", "Xpulse 200", "Vida V1"],
        "Bajaj": ["Pulsar 125", "Pulsar 150", "Pulsar N160", "Chetak", "Platina 110", "Avenger 220", "Dominar 400"],
        "Yamaha": ["Fascino 125", "RayZR 125", "FZ-S", "MT-15", "R15", "Aerox 155"],
        "Suzuki": ["Access 125", "Burgman Street", "Avenis", "Gixxer", "Gixxer SF"],
        "Royal Enfield": ["Classic 350", "Hunter 350", "Meteor 350", "Himalayan", "Bullet 350"],
        "Ola Electric": ["S1 X", "S1 Pro", "S1 Air", "Roadster X"],
        "Ather Energy": ["450S", "450X", "Rizta"],
        "KTM": ["Duke 200", "Duke 250", "RC 200", "Adventure 250"],
        "Jawa": ["42", "Jawa 350", "Yezdi Roadster"],
        "Piaggio": ["Vespa LX 125", "Vespa VXL 150"],
        "Aprilia": ["SR 125", "SR 160", "RS 457"],
        "Harley-Davidson": ["X440", "Nightster", "Sportster S"],
        "Kinetic Green": ["Zing", "E-Luna", "Flex"],
    },
    "four_wheeler": {
        "Maruti Suzuki": ["Alto K10", "WagonR", "Swift", "Dzire", "Baleno", "Fronx", "Brezza", "Ertiga", "XL6", "Grand Vitara", "Jimny", "Ciaz"],
        "Hyundai": ["Grand i10 Nios", "Exter", "i20", "Venue", "Creta", "Alcazar", "Tucson", "Verna", "Ioniq 5"],
        "Tata Motors": ["Tiago", "Tigor", "Altroz", "Punch", "Nexon", "Curvv", "Harrier", "Safari", "Tiago EV", "Nexon EV"],
        "Mahindra": ["XUV300", "XUV 3XO", "Thar", "Thar Roxx", "Scorpio", "Scorpio-N", "XUV700", "Bolero", "XUV400"],
        "Honda": ["Amaze", "City", "Elevate", "WR-V"],
        "Toyota": ["Glanza", "Taisor", "Urban Cruiser Hyryder", "Innova Crysta", "Innova Hycross", "Fortuner"],
        "Kia": ["Sonet", "Seltos", "Carens", "Carnival", "EV6"],
        "MG": ["Comet EV", "Astor", "Hector", "ZS EV", "Windsor EV"],
        "Renault": ["Kwid", "Triber", "Kiger"],
        "Volkswagen": ["Polo", "Virtus", "Taigun", "Tiguan"],
        "Skoda": ["Slavia", "Kushaq", "Kylaq", "Octavia"],
        "Nissan": ["Magnite", "Kicks"],
        "Ford": ["Figo", "Aspire", "EcoSport", "Endeavour"],
        "BMW": ["2 Series Gran Coupe", "3 Series", "5 Series", "X1", "X3", "iX"],
        "Mercedes-Benz": ["A-Class", "C-Class", "E-Class", "GLA", "GLC", "EQS"],
        "Audi": ["A4", "A6", "Q3", "Q5", "Q7", "e-tron"],
        "Tesla": ["Model 3", "Model Y"],
        "BYD": ["Atto 3", "eMAX 7", "Seal"],
        "Jeep": ["Compass", "Meridian", "Wrangler"],
        "Citroen": ["C3", "eC3", "C3 Aircross", "Basalt"],
    },
}


PUBLIC_EMAIL_DOMAINS = {
    "gmail.com", "googlemail.com", "yahoo.com", "yahoo.in", "yahoo.co.in",
    "outlook.com", "hotmail.com", "live.com", "msn.com", "icloud.com",
    "me.com", "mac.com", "rediffmail.com", "proton.me", "protonmail.com",
    "aol.com", "mail.com", "yandex.com", "zoho.com",
}


def company_domains(company_name: str | None) -> list[str]:
    if not company_name:
        return []
    company = COMPANY_BY_NAME.get(company_name.strip().casefold())
    return list(company["domains"]) if company else []


def is_listed_company(company_name: str | None) -> bool:
    return bool(company_name) and company_name.strip().casefold() in COMPANY_BY_NAME


def email_matches_company(work_email: str, company_name: str | None) -> bool:
    domains = company_domains(company_name)
    domain = work_email.rsplit("@", 1)[-1].lower()
    if not domains:
        # A company entered by hand has no known domains. Accept a work email
        # domain, but reject personal email providers. An admin then reviews it.
        return domain not in PUBLIC_EMAIL_DOMAINS
    return domain in domains
