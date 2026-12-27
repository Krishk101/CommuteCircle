import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import type { FormEvent, ReactNode } from "react";
import { ConfirmDialog } from "./components/ConfirmDialog";
import { RideMap } from "./components/RideMap";
import { SosDialog } from "./components/SosDialog";
import { api } from "./lib/api";
import { dayKey, formatChatDay } from "./lib/format";

type Page = "home" | "find" | "offer" | "dashboard" | "profile" | "admin";
type User = {
  id: number;
  name: string;
  email: string | null;
  phone: string | null;
  phone_verified: boolean;
  email_verified: boolean;
  is_verified: boolean;
  driver_license_status?: string;
  role: string;
  photo_url?: string | null;
  company?: string | null;
};
type Ride = {
  id: number;
  driver_name: string;
  origin: string;
  destination: string;
  departure_time: string;
  vehicle_type: string | null;
  total_seats?: number;
  available_seats: number;
  pickup_location: string;
  status: string;
  price_type?: string | null;
  price_per_seat?: number | null;
  driver_rating?: number | null;
  driver_review_count?: number;
};
type SavedSearch = {
  id: number;
  origin: string | null;
  destination: string | null;
  departure_time: string | null;
  max_price: number | null;
  min_seats: number | null;
};
type FavouriteRoute = { id: number; origin: string; destination: string };
type CancellationPolicy = { free_cancellation_minutes: number; summary: string; rules: string[] };
type Vehicle = {
  make?: string | null;
  model: string;
  registration_number: string | null;
  license_number_set: boolean;
  vehicle_type: string;
  capacity: number;
  license_status: string;
  license_file_name?: string | null;
  color?: string | null;
  license_expiry?: string | null;
};
type VehicleDetails = {
  make: string;
  model: string;
  registration_number: string;
  license_number: string;
  vehicle_type: string;
  capacity: number;
  color: string;
  license_expiry: string;
};
type NoticeTone = "success" | "error" | "info";
type MessageHandler = (value: string, tone?: NoticeTone) => void;
type ProfileTab = "account" | "workplace" | "driver";

function FieldError({ id, message }: { id: string; message?: string }) {
  if (!message) return null;
  return (
    <p id={id} role="alert" className="mt-1.5 flex items-start gap-1.5 text-xs font-semibold text-rose-700">
      <Icon name="alert" className="mt-0.5 h-3.5 w-3.5 shrink-0" />{message}
    </p>
  );
}

const REG_NUMBER_INDIA = /^[A-Z]{2}\d{1,2}[A-Z]{0,3}\d{1,6}$/;
const REG_NUMBER_BHARAT = /^\d{2}BH\d{4}[A-Z]{1,2}$/;
const LICENSE_NUMBER_INDIA = /^[A-Z]{2}[A-Z0-9]{10,18}$/;
const EMAIL_PATTERN = /^[^@\s]+@[^@\s]+\.[^@\s]+$/;

function validateVehicleDetails(value: VehicleDetails, licenseNumberSet?: boolean) {
  const errors: Partial<Record<keyof VehicleDetails, string>> = {};
  if (value.make.trim().length < 2) errors.make = "Enter the vehicle brand or company (at least 2 characters).";
  if (!value.model.trim()) errors.model = "Enter the vehicle model.";
  const registration = value.registration_number.replace(/[\s-]/g, "").toUpperCase();
  if (!registration) errors.registration_number = "Enter the registration number from your RC.";
  else if (!REG_NUMBER_INDIA.test(registration) && !REG_NUMBER_BHARAT.test(registration)) errors.registration_number = "Enter a valid registration number, for example DL 3C AB 1234.";
  const licence = value.license_number.replace(/[\s-]/g, "").toUpperCase();
  if (!licence && !licenseNumberSet) errors.license_number = "Enter your driving licence number.";
  else if (licence && !LICENSE_NUMBER_INDIA.test(licence)) errors.license_number = "Enter a valid Indian driving licence number.";
  if (!value.license_expiry) errors.license_expiry = "Choose your licence expiry date.";
  else if (value.license_expiry < todayLocal()) errors.license_expiry = "The licence expiry date must be today or later.";
  return errors;
}
type SearchPreset = { origin: string; destination: string };

const companies: { name: string; domains: string[] }[] = [
  { name: "HCLTech", domains: ["hcltech.com", "hcl.com"] },
  { name: "Infosys", domains: ["infosys.com"] },
  { name: "Tech Mahindra", domains: ["techmahindra.com"] },
  { name: "EY", domains: ["ey.com", "in.ey.com"] },
  { name: "TCS", domains: ["tcs.com"] },
  { name: "Wipro", domains: ["wipro.com"] },
  { name: "Accenture", domains: ["accenture.com"] },
  { name: "Cognizant", domains: ["cognizant.com"] },
  { name: "Capgemini", domains: ["capgemini.com"] },
  { name: "Deloitte", domains: ["deloitte.com"] },
  { name: "KPMG", domains: ["kpmg.com"] },
  { name: "PwC", domains: ["pwc.com", "in.pwc.com"] },
  { name: "IBM", domains: ["ibm.com"] },
  { name: "Google", domains: ["google.com"] },
  { name: "Microsoft", domains: ["microsoft.com"] },
  { name: "Amazon", domains: ["amazon.com", "amazon.in"] },
  { name: "Adobe", domains: ["adobe.com"] },
  { name: "Genpact", domains: ["genpact.com"] },
  { name: "NTT DATA", domains: ["nttdata.com"] },
  { name: "DXC Technology", domains: ["dxc.com"] },
  { name: "HDFC Bank", domains: ["hdfcbank.com"] },
  { name: "ICICI Bank", domains: ["icicibank.com"] },
  { name: "Samsung", domains: ["samsung.com"] },
  { name: "Samsung R&D Institute", domains: ["samsung.com"] },
  { name: "Bharti Airtel", domains: ["airtel.in", "airtel.com"] },
  { name: "Reliance Jio", domains: ["jio.com", "ril.com"] },
  { name: "Flipkart", domains: ["flipkart.com"] },
  { name: "Paytm", domains: ["paytm.com", "paytm.in"] },
  { name: "Zomato", domains: ["zomato.com"] },
  { name: "Swiggy", domains: ["swiggy.in", "swiggy.com"] },
  { name: "MakeMyTrip", domains: ["makemytrip.com"] },
  { name: "Nagarro", domains: ["nagarro.com"] },
  { name: "Persistent Systems", domains: ["persistent.com"] },
  { name: "LTIMindtree", domains: ["ltimindtree.com"] },
  { name: "Mphasis", domains: ["mphasis.com"] },
  { name: "Oracle", domains: ["oracle.com"] },
  { name: "SAP", domains: ["sap.com"] },
  { name: "Salesforce", domains: ["salesforce.com"] },
  { name: "Cisco", domains: ["cisco.com"] },
  { name: "Qualcomm", domains: ["qualcomm.com"] },
  { name: "NVIDIA", domains: ["nvidia.com"] },
  { name: "PayU", domains: ["payu.in", "payu.com"] },
  { name: "Policybazaar", domains: ["policybazaar.com"] },
  { name: "Nykaa", domains: ["nykaa.com"] },
  { name: "Ola", domains: ["olacabs.com", "olaelectric.com"] },
  { name: "Uber", domains: ["uber.com"] },
  { name: "Hero MotoCorp", domains: ["heromotocorp.com"] },
  { name: "TVS Motor", domains: ["tvsmotor.com"] },
  { name: "Bajaj Auto", domains: ["bajajauto.com"] },
  { name: "Maruti Suzuki", domains: ["marutisuzuki.com"] },
  { name: "Tata Motors", domains: ["tatamotors.com"] },
];

const vehicleBrands: Record<string, Record<string, string[]>> = {
  two_wheeler: {
    Honda: ["Activa 6G", "Activa 125", "Dio", "Shine 125", "SP 125", "Unicorn", "Hornet 2.0", "CB350"],
    TVS: ["Jupiter", "Ntorq 125", "Raider 125", "Apache RTR 160", "Apache RTR 200", "iQube", "Scooty Pep+"],
    Hero: ["Splendor Plus", "HF Deluxe", "Passion Pro", "Glamour", "Xoom 110", "Xpulse 200", "Vida V1"],
    Bajaj: ["Pulsar 125", "Pulsar 150", "Pulsar N160", "Chetak", "Platina 110", "Avenger 220", "Dominar 400"],
    Yamaha: ["Fascino 125", "RayZR 125", "FZ-S", "MT-15", "R15", "Aerox 155"],
    Suzuki: ["Access 125", "Burgman Street", "Avenis", "Gixxer", "Gixxer SF"],
    "Royal Enfield": ["Classic 350", "Hunter 350", "Meteor 350", "Himalayan", "Bullet 350"],
    "Ola Electric": ["S1 X", "S1 Pro", "S1 Air", "Roadster X"],
    "Ather Energy": ["450S", "450X", "Rizta"],
    KTM: ["Duke 200", "Duke 250", "RC 200", "Adventure 250"],
    Jawa: ["42", "Jawa 350", "Yezdi Roadster"],
    Piaggio: ["Vespa LX 125", "Vespa VXL 150"],
    Aprilia: ["SR 125", "SR 160", "RS 457"],
    "Harley-Davidson": ["X440", "Nightster", "Sportster S"],
    "Kinetic Green": ["Zing", "E-Luna", "Flex"],
  },
  four_wheeler: {
    "Maruti Suzuki": ["Alto K10", "WagonR", "Swift", "Dzire", "Baleno", "Fronx", "Brezza", "Ertiga", "XL6", "Grand Vitara", "Jimny", "Ciaz"],
    Hyundai: ["Grand i10 Nios", "Exter", "i20", "Venue", "Creta", "Alcazar", "Tucson", "Verna", "Ioniq 5"],
    "Tata Motors": ["Tiago", "Tigor", "Altroz", "Punch", "Nexon", "Curvv", "Harrier", "Safari", "Tiago EV", "Nexon EV"],
    Mahindra: ["XUV300", "XUV 3XO", "Thar", "Thar Roxx", "Scorpio", "Scorpio-N", "XUV700", "Bolero", "XUV400"],
    Honda: ["Amaze", "City", "Elevate", "WR-V"],
    Toyota: ["Glanza", "Taisor", "Urban Cruiser Hyryder", "Innova Crysta", "Innova Hycross", "Fortuner"],
    Kia: ["Sonet", "Seltos", "Carens", "Carnival", "EV6"],
    MG: ["Comet EV", "Astor", "Hector", "ZS EV", "Windsor EV"],
    Renault: ["Kwid", "Triber", "Kiger"],
    Volkswagen: ["Polo", "Virtus", "Taigun", "Tiguan"],
    Skoda: ["Slavia", "Kushaq", "Kylaq", "Octavia"],
    Nissan: ["Magnite", "Kicks"],
    Ford: ["Figo", "Aspire", "EcoSport", "Endeavour"],
    BMW: ["2 Series Gran Coupe", "3 Series", "5 Series", "X1", "X3", "iX"],
    "Mercedes-Benz": ["A-Class", "C-Class", "E-Class", "GLA", "GLC", "EQS"],
    Audi: ["A4", "A6", "Q3", "Q5", "Q7", "e-tron"],
    Tesla: ["Model 3", "Model Y"],
    BYD: ["Atto 3", "eMAX 7", "Seal"],
    Jeep: ["Compass", "Meridian", "Wrangler"],
    Citroen: ["C3", "eC3", "C3 Aircross", "Basalt"],
  },
};

const emptyVehicleDetails = (vehicleType = "four_wheeler"): VehicleDetails => ({
  vehicle_type: vehicleType,
  make: "",
  model: "",
  color: "",
  registration_number: "",
  license_number: "",
  license_expiry: "",
  capacity: vehicleType === "two_wheeler" ? 2 : 4,
});

const localDateTimeMin = () => {
  const date = new Date(Date.now() - new Date().getTimezoneOffset() * 60_000);
  return date.toISOString().slice(0, 16);
};
const todayLocal = () => localDateTimeMin().slice(0, 10);
const pretty = (value: string) => value.replaceAll("_", " ");
const formatDeparture = (value: string) => {
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "Departure time to be confirmed";
  return date.toLocaleString("en-IN", { dateStyle: "medium", timeStyle: "short" });
};
const priceLabel = (ride: { price_type?: string | null; price_per_seat?: number | null }) =>
  ride.price_type === "paid" && ride.price_per_seat ? `₹${ride.price_per_seat} per person` : "Free ride";
const badgeTone = (status: string) => {
  if (["approved", "accepted", "scheduled"].includes(status)) return "badge badge-green";
  if (["pending", "requested"].includes(status)) return "badge badge-amber";
  if (["rejected", "cancelled"].includes(status)) return "badge badge-red";
  return "badge badge-slate";
};
const weekDays = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"];

const locationGroups = [
  { city: "Delhi", places: ["Delhi", "Connaught Place (CP)", "Karol Bagh", "Dwarka", "Dwarka Sector 21", "Rohini", "Pitampura", "Saket", "Nehru Place", "Lajpat Nagar", "Vasant Kunj", "Janakpuri", "Punjabi Bagh", "Okhla", "Aerocity", "IGI Airport", "Kashmere Gate", "New Delhi Railway Station", "Anand Vihar", "Mayur Vihar", "Preet Vihar", "Dhaula Kuan", "Rajouri Garden", "Chandni Chowk"] },
  { city: "Noida & Greater Noida", places: ["Noida", "Sector 15", "Sector 16", "Sector 18", "Sector 50", "Sector 51", "Sector 52", "Sector 62", "Sector 63", "Sector 76", "Sector 78", "Sector 93", "Sector 104", "Sector 125", "Sector 127", "Sector 132", "Sector 137", "Sector 142", "Film City", "NSEZ", "Botanical Garden Metro", "Noida City Centre", "Pari Chowk", "Greater Noida", "Greater Noida West", "Knowledge Park"] },
  { city: "Gurugram", places: ["Gurugram", "Cyber City", "Cyber Hub", "Udyog Vihar", "Golf Course Road", "Golf Course Extension Road", "Sohna Road", "MG Road", "Sector 29", "Sector 44", "Sector 48", "Sector 49", "Sector 54", "Sector 56", "Sector 57", "Millennium City Centre", "IFFCO Chowk", "Rajiv Chowk", "Manesar"] },
  { city: "Faridabad", places: ["Faridabad", "Neelam Chowk Ajronda", "Badarpur Border", "Sector 12", "Sector 15", "Sector 16", "Sector 21C", "Sector 28", "Sector 37", "NIT Faridabad", "Surajkund", "Bata Chowk", "Ballabgarh", "Old Faridabad"] },
  { city: "Ghaziabad", places: ["Ghaziabad", "Indirapuram", "Vaishali", "Kaushambi", "Raj Nagar Extension", "Raj Nagar", "Crossings Republik", "Ghaziabad Junction", "Mohan Nagar", "Sahibabad", "Vasundhara", "Modinagar"] },
  { city: "Delhi NCR", places: ["Bahadurgarh", "Sonipat", "Kundli", "Bhiwadi", "Hapur"] },
];

const popularRoutes: SearchPreset[] = [
  { origin: "Noida Sector 62", destination: "Cyber City" },
  { origin: "Dwarka Sector 21", destination: "Nehru Place" },
  { origin: "Indirapuram", destination: "Connaught Place (CP)" },
  { origin: "Faridabad Sector 15", destination: "Saket" },
];

type IconName = "car" | "scooter" | "shield" | "route" | "arrow" | "pin" | "menu" | "close" | "check" | "clock" | "users" | "refresh" | "mail" | "arrowLeft" | "camera" | "building" | "chart" | "alert" | "bell" | "phone" | "send" | "logout" | "chevron" | "message" | "star" | "heart" | "map" | "siren" | "bookmark";

function Icon({ name, className = "h-5 w-5" }: { name: IconName; className?: string }) {
  const paths: Record<IconName, ReactNode> = {
    car: <><path d="m5 11 1.5-4.5A2 2 0 0 1 8.4 5h7.2a2 2 0 0 1 1.9 1.5L19 11" /><path d="M3 11h18v7H3z" /><path d="M6 18v2m12-2v2M6 14h.01M18 14h.01" /></>,
    scooter: <><circle cx="7" cy="18" r="2" /><circle cx="18" cy="18" r="2" /><path d="M8 18h6l-2-7h4l2 7M11 11H8l-1 4h3m8-4 2-3" /></>,
    shield: <><path d="M12 22s8-4 8-11V5l-8-3-8 3v6c0 7 8 11 8 11Z" /><path d="m9 12 2 2 4-4" /></>,
    route: <><circle cx="6" cy="19" r="2" /><circle cx="18" cy="5" r="2" /><path d="M8 19h2a4 4 0 0 0 4-4V9a4 4 0 0 1 4-4" /></>,
    arrow: <><path d="M5 12h14" /><path d="m13 6 6 6-6 6" /></>,
    arrowLeft: <><path d="M19 12H5" /><path d="m11 18-6-6 6-6" /></>,
    pin: <><path d="M20 10c0 5-8 12-8 12S4 15 4 10a8 8 0 1 1 16 0Z" /><circle cx="12" cy="10" r="2.5" /></>,
    menu: <><path d="M4 7h16M4 12h16M4 17h16" /></>,
    close: <><path d="m6 6 12 12M18 6 6 18" /></>,
    check: <><path d="m5 12 4.5 4.5L19 7" /></>,
    clock: <><circle cx="12" cy="12" r="9" /><path d="M12 7v5l3 2" /></>,
    users: <><circle cx="9" cy="8" r="3.5" /><path d="M2.5 20a6.5 6.5 0 0 1 13 0" /><path d="M16 4.5a3.5 3.5 0 0 1 0 7M18 14.5a5.5 5.5 0 0 1 3.5 5.5" /></>,
    refresh: <><path d="M20 11a8 8 0 0 0-14.5-4.5L4 8" /><path d="M4 4v4h4" /><path d="M4 13a8 8 0 0 0 14.5 4.5L20 16" /><path d="M20 20v-4h-4" /></>,
    mail: <><rect x="3" y="5" width="18" height="14" rx="2" /><path d="m4 7 8 6 8-6" /></>,
    camera: <><path d="M4 8h3l1.5-2h7L17 8h3v11H4z" /><circle cx="12" cy="13.5" r="3" /></>,
    building: <><path d="M4 21V5a2 2 0 0 1 2-2h8a2 2 0 0 1 2 2v16" /><path d="M16 9h2a2 2 0 0 1 2 2v10M8 7h4M8 11h4M8 15h4M2 21h20" /></>,
    chart: <><path d="M4 20V10M10 20V4M16 20v-7M22 20H2" /></>,
    alert: <><path d="M12 3 2 20h20L12 3Z" /><path d="M12 9v5M12 17h.01" /></>,
    bell: <><path d="M6 9a6 6 0 1 1 12 0c0 5 2 6 2 6H4s2-1 2-6Z" /><path d="M10 20a2 2 0 0 0 4 0" /></>,
    phone: <><path d="M5 4h4l2 5-2.5 1.5a12 12 0 0 0 5 5L15 13l5 2v4a2 2 0 0 1-2.2 2A16 16 0 0 1 3 6.2 2 2 0 0 1 5 4Z" /></>,
    send: <><path d="M22 2 11 13" /><path d="M22 2 15 22l-4-9-9-4 20-7Z" /></>,
    logout: <><path d="M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4" /><path d="m16 17 5-5-5-5M21 12H9" /></>,
    chevron: <><path d="m6 9 6 6 6-6" /></>,
    message: <><path d="M21 11.5a8.5 8.5 0 0 1-8.5 8.5H7l-4 3V11.5a8.5 8.5 0 0 1 8.5-8.5h1A8.5 8.5 0 0 1 21 11.5Z" /><path d="M8 10.5h8M8 14.5h5" /></>,
    star: <path d="m12 3 2.7 5.6 6.1.9-4.4 4.3 1 6.1L12 17l-5.4 2.9 1-6.1L3.2 9.5l6.1-.9L12 3Z" />,
    heart: <path d="M20.8 5.6a5 5 0 0 0-7.1 0L12 7.3l-1.7-1.7a5 5 0 0 0-7.1 7.1L12 21l8.8-8.3a5 5 0 0 0 0-7.1Z" />,
    map: <><path d="m3 6 6-2 6 2 6-2v14l-6 2-6-2-6 2V6Z" /><path d="M9 4v14M15 6v14" /></>,
    siren: <><path d="M6 18v-5a6 6 0 0 1 12 0v5" /><path d="M4 18h16v3H4zM12 2v2M4.9 5.9l1.4 1.4M19.1 5.9l-1.4 1.4" /></>,
    bookmark: <path d="M6 3h12v18l-6-4-6 4V3Z" />,
  };
  return <svg aria-hidden="true" focusable="false" className={className} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">{paths[name]}</svg>;
}

function Stars({ value, count, className = "" }: { value?: number | null; count?: number; className?: string }) {
  if (!count || value == null) return null;
  return (
    <span className={`inline-flex items-center gap-1 text-xs font-bold text-[#8a5a0b] ${className}`} title={`${value.toFixed(1)} out of 5 from ${count} ${count === 1 ? "review" : "reviews"}`}>
      <Icon name="star" className="h-3.5 w-3.5 text-[#e2a43a] fill-[#f2b33d]" />
      <span>{value.toFixed(1)}</span>
      <span className="font-medium text-[#7a8b82]">({count})</span>
    </span>
  );
}

function savedSearchLabel(saved: Pick<SavedSearch, "origin" | "destination" | "departure_time" | "max_price" | "min_seats">) {
  const parts: string[] = [];
  if (saved.origin || saved.destination) parts.push(`${saved.origin || "Anywhere"} → ${saved.destination || "Anywhere"}`);
  if (saved.departure_time) parts.push(`around ${saved.departure_time}`);
  if (saved.max_price != null) parts.push(saved.max_price === 0 ? "free" : `up to ₹${saved.max_price}`);
  if (saved.min_seats != null) parts.push(`${saved.min_seats}+ seats`);
  return parts.join(" · ");
}

function App() {
  const [page, setPage] = useState<Page>("home");
  const [searchPreset, setSearchPreset] = useState<SearchPreset | null>(null);
  const [user, setUser] = useState<User | null>(null);
  const [authOpen, setAuthOpen] = useState(false);
  const [authMode, setAuthMode] = useState<"login" | "register">("login");
  const [otpChallenge, setOtpChallenge] = useState<{ challenge_id: number; dev_code?: string } | null>(null);
  const [resendSeconds, setResendSeconds] = useState(0);
  const [signupName, setSignupName] = useState("");
  const [signupPhone, setSignupPhone] = useState("");
  const [signupEmail, setSignupEmail] = useState("");
  const [signupCompany, setSignupCompany] = useState("");
  const [signupWantsDriver, setSignupWantsDriver] = useState(false);
  const [authPassword, setAuthPassword] = useState("");
  const [signupCode, setSignupCode] = useState("");
  const [verifiedSignupPhone, setVerifiedSignupPhone] = useState("");
  const [authError, setAuthError] = useState("");
  const [authFieldErrors, setAuthFieldErrors] = useState<Record<string, string>>({});
  const [otpError, setOtpError] = useState("");
  const [authLoading, setAuthLoading] = useState(false);
  const [showPassword, setShowPassword] = useState(false);
  const [notice, setNotice] = useState<{ text: string; tone: NoticeTone; id: number } | null>(null);
  const [profileTab, setProfileTab] = useState<ProfileTab>("account");
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const [userMenuOpen, setUserMenuOpen] = useState(false);
  const pendingPage = useRef<Page | null>(null);
  const setMessage = useCallback((text: string, tone: NoticeTone = "success") => {
    setNotice({ text, tone, id: Date.now() });
  }, []);
  const clearAuthFieldError = useCallback((field: string) => {
    setAuthFieldErrors((current) => (current[field] ? { ...current, [field]: "" } : current));
  }, []);
  const validSignupPhone = /^[6-9]\d{9}$/.test(signupPhone);
  const passwordRequirements = [
    { label: "At least 8 characters", met: authPassword.length >= 8 },
    { label: "One uppercase letter", met: /[A-Z]/.test(authPassword) },
    { label: "One lowercase letter", met: /[a-z]/.test(authPassword) },
    { label: "One special character (for example !@#)", met: /[^A-Za-z0-9]/.test(authPassword) },
  ];
  const validSignupPassword = passwordRequirements.every((requirement) => requirement.met);
  const validSignupEmail = !signupEmail || EMAIL_PATTERN.test(signupEmail);
  const signupReady = signupName.trim().length >= 2 && validSignupPhone && validSignupPassword
    && validSignupEmail && verifiedSignupPhone === signupPhone && signupCompany.trim().length >= 2;

  useEffect(() => {
    api("/auth/session").then((session) => {
      if (session.user) setUser(session.user);
    }).catch(() => {
      // The public pages still work when the API is offline; errors show when a request needs it.
    });
  }, []);

  useEffect(() => {
    if (!notice) return;
    const timer = window.setTimeout(() => setNotice(null), notice.tone === "error" ? 8000 : 5000);
    return () => window.clearTimeout(timer);
  }, [notice]);

  useEffect(() => {
    if (!resendSeconds) return;
    const timer = window.setTimeout(() => setResendSeconds((seconds) => Math.max(0, seconds - 1)), 1000);
    return () => window.clearTimeout(timer);
  }, [resendSeconds]);

  useEffect(() => {
    if (!authOpen) return;
    const closeOnEscape = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        setAuthOpen(false);
        setAuthError("");
        setAuthPassword("");
      }
    };
    const previousOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    window.addEventListener("keydown", closeOnEscape);
    return () => {
      document.body.style.overflow = previousOverflow;
      window.removeEventListener("keydown", closeOnEscape);
    };
  }, [authOpen]);

  function resetSignup() {
    setOtpError("");
    setOtpChallenge(null);
    setResendSeconds(0);
    setSignupName("");
    setSignupPhone("");
    setSignupEmail("");
    setSignupCompany("");
    setSignupWantsDriver(false);
    setSignupCode("");
    setVerifiedSignupPhone("");
  }

  function openAuth(mode: "login" | "register") {
    resetSignup();
    setAuthMode(mode);
    setAuthPassword("");
    setAuthError("");
    setAuthFieldErrors({});
    setShowPassword(false);
    setAuthOpen(true);
  }

  function closeAuth() {
    setAuthOpen(false);
    setAuthError("");
    setAuthFieldErrors({});
    setAuthPassword("");
    setShowPassword(false);
    resetSignup();
  }

  function finishAuth(nextUser: User, redirect?: Page, nextProfileTab?: ProfileTab) {
    setUser(nextUser);
    setAuthOpen(false);
    setAuthPassword("");
    setAuthError("");
    setAuthFieldErrors({});
    resetSignup();
    const target = pendingPage.current ?? redirect;
    pendingPage.current = null;
    if (target) {
      if (target === "profile") setProfileTab(nextProfileTab ?? "account");
      setPage(target);
      window.scrollTo({ top: 0 });
    }
  }

  async function authenticate(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const identifier = String(form.get("identifier") ?? "").trim();
    const password = String(form.get("password") ?? "");
    const errors: Record<string, string> = {};
    if (!identifier) errors.identifier = "Enter your phone number or email.";
    if (!password) errors.password = "Enter your password.";
    setAuthFieldErrors(errors);
    setAuthError("");
    if (Object.keys(errors).length) return;
    setAuthLoading(true);
    try {
      const body = await api("/auth/login", {
        method: "POST",
        body: JSON.stringify({ identifier, password }),
      });
      finishAuth(body.user);
      setMessage("Signed in. Welcome back.");
    } catch (error) {
      setAuthError(error instanceof Error ? error.message : "Authentication failed");
    } finally {
      setAuthLoading(false);
    }
  }

  async function sendSignupCode() {
    if (!validSignupPhone) {
      setAuthFieldErrors((current) => ({ ...current, phone: "Enter a valid 10-digit mobile number starting with 6 or 9." }));
      return;
    }
    clearAuthFieldError("phone");
    setAuthError("");
    setOtpError("");
    setAuthLoading(true);
    try {
      const body = await api("/auth/signup-otp", {
        method: "POST",
        body: JSON.stringify({ phone: signupPhone }),
      });
      setOtpChallenge(body);
      setResendSeconds(60);
      setSignupCode("");
      setVerifiedSignupPhone("");
    } catch (error) {
      setAuthFieldErrors((current) => ({ ...current, phone: error instanceof Error ? error.message : "Could not send verification code. Try again." }));
    } finally {
      setAuthLoading(false);
    }
  }

  async function verifySignup() {
    if (!otpChallenge) return;
    if (signupCode.length !== 6) {
      setOtpError("Enter the 6-digit code sent to your mobile number.");
      return;
    }
    setOtpError("");
    setAuthError("");
    setAuthLoading(true);
    try {
      await api("/auth/verify-phone", {
        method: "POST",
        body: JSON.stringify({ challenge_id: otpChallenge.challenge_id, code: signupCode }),
      });
      setVerifiedSignupPhone(signupPhone);
      clearAuthFieldError("phone");
    } catch (error) {
      setOtpError(error instanceof Error ? error.message : "Phone verification failed. Try again.");
    } finally {
      setAuthLoading(false);
    }
  }

  async function resendSignupCode() {
    if (!otpChallenge) return;
    setOtpError("");
    setAuthError("");
    setAuthLoading(true);
    try {
      setOtpChallenge(await api("/auth/resend-phone", {
        method: "POST",
        body: JSON.stringify({ challenge_id: otpChallenge.challenge_id }),
      }));
      setResendSeconds(60);
      setSignupCode("");
      setVerifiedSignupPhone("");
    } catch (error) {
      setOtpError(error instanceof Error ? error.message : "Could not resend the code. Try again.");
    } finally {
      setAuthLoading(false);
    }
  }

  async function createAccount(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const errors: Record<string, string> = {};
    if (signupName.trim().length < 2) errors.name = "Enter your full name (at least 2 characters).";
    if (!validSignupPhone) errors.phone = "Enter a valid 10-digit mobile number starting with 6 or 9.";
    else if (!otpChallenge) errors.phone = "Send an OTP to your mobile number, then verify it.";
    else if (verifiedSignupPhone !== signupPhone) errors.phone = "Verify your mobile number with the 6-digit code to continue.";
    if (signupCompany.trim().length < 2) errors.company = "Enter your company name (at least 2 characters).";
    if (!validSignupEmail) errors.email = "Enter a valid email address, or leave this field empty.";
    if (!validSignupPassword) errors.password = "Your password must meet all four requirements below.";
    setAuthFieldErrors(errors);
    setAuthError("");
    if (Object.keys(errors).length || !otpChallenge || !signupReady) return;
    setAuthLoading(true);
    try {
      const body = await api("/auth/register", {
        method: "POST",
        body: JSON.stringify({
          challenge_id: otpChallenge.challenge_id,
          name: signupName.trim(),
          email: signupEmail.trim() || null,
          phone: signupPhone,
          password: authPassword,
          company: signupCompany.trim(),
        }),
      });
      finishAuth(body.user, signupWantsDriver ? "profile" : undefined, signupWantsDriver ? "workplace" : undefined);
      setMessage(signupWantsDriver ? "Account created. Verify your work email to finish driver setup." : "Account created. Welcome to CommuteCircle.");
    } catch (error) {
      setAuthError(error instanceof Error ? error.message : "Could not create account");
    } finally {
      setAuthLoading(false);
    }
  }

  async function logout() {
    let logoutError: string | null = null;
    try {
      await api("/auth/logout", { method: "POST" });
    } catch (error) {
      logoutError = error instanceof Error ? error.message : "Could not end your session";
    }
    setUser(null);
    setPage("home");
    setSearchPreset(null);
    setMobileMenuOpen(false);
    setUserMenuOpen(false);
    if (logoutError) setMessage(logoutError, "error");
    else setMessage("Signed out. See you soon.");
  }

  function navigate(next: Page, preset?: SearchPreset) {
    setMobileMenuOpen(false);
    setUserMenuOpen(false);
    if (!user && ["offer", "dashboard", "profile", "admin"].includes(next)) {
      pendingPage.current = next;
      openAuth("login");
      return;
    }
    setNotice(null);
    if (next === "find") setSearchPreset(preset ?? null);
    if (next === "profile") setProfileTab("account");
    setPage(next);
    window.scrollTo({ top: 0 });
  }

  function goHome() {
    setNotice(null);
    setMobileMenuOpen(false);
    setUserMenuOpen(false);
    setPage("home");
    window.scrollTo({ top: 0 });
  }

  return (
    <div className="flex min-h-screen flex-col bg-[#f7f8f4] text-[#172b23]">
      <header className="site-header sticky top-0 z-40">
        <nav aria-label="Main navigation" className="mx-auto flex max-w-7xl items-center gap-3 px-4 py-2.5 sm:px-6">
          <button onClick={goHome} className="brand-type flex shrink-0 items-center gap-2.5 text-left text-[17px] font-extrabold tracking-tight text-white" aria-label="CommuteCircle home">
            <span className="brand-mark grid h-9 w-9 place-items-center rounded-xl"><Icon name="route" className="h-5 w-5" /></span>
            <span className="flex flex-col leading-none">
              <span>Commute<span className="text-[#8fe2ae]">Circle</span></span>
              <span className="mt-1 hidden text-[9px] font-bold uppercase tracking-[0.2em] text-[#8fa79a] sm:block">Delhi NCR</span>
            </span>
          </button>
          <div className="mx-auto hidden items-center gap-0.5 rounded-full border border-white/10 bg-white/[0.04] p-1 lg:flex">
            <button onClick={goHome} aria-current={page === "home" ? "page" : undefined} className={`topnav-link ${page === "home" ? "topnav-link-active" : ""}`}>Home</button>
            <button onClick={() => navigate("find")} aria-current={page === "find" ? "page" : undefined} className={`topnav-link ${page === "find" ? "topnav-link-active" : ""}`}><Icon name="route" className="h-4 w-4" />Find a ride</button>
            <button onClick={() => navigate("offer")} aria-current={page === "offer" ? "page" : undefined} className={`topnav-link ${page === "offer" ? "topnav-link-active" : ""}`}><Icon name="car" className="h-4 w-4" />Offer a ride</button>
            {user && <>
              <button onClick={() => navigate("dashboard")} aria-current={page === "dashboard" ? "page" : undefined} className={`topnav-link ${page === "dashboard" ? "topnav-link-active" : ""}`}><Icon name="message" className="h-4 w-4" />My rides</button>
              <button onClick={() => navigate("profile")} aria-current={page === "profile" ? "page" : undefined} className={`topnav-link ${page === "profile" ? "topnav-link-active" : ""}`}><Icon name="users" className="h-4 w-4" />Profile</button>
              {user.role === "admin" && <button onClick={() => navigate("admin")} aria-current={page === "admin" ? "page" : undefined} className={`topnav-link ${page === "admin" ? "topnav-link-active" : ""}`}>Admin</button>}
            </>}
          </div>
          <div className="ml-auto flex items-center gap-1.5 lg:ml-0">
            {user && <NotificationBell navigate={navigate} />}
            {user ? (
              <div className="relative">
                <button type="button" aria-haspopup="menu" aria-expanded={userMenuOpen} onClick={() => setUserMenuOpen((open) => !open)} className="header-account">
                  {user.photo_url ? <img src={user.photo_url} alt="" className="h-8 w-8 shrink-0 rounded-full border border-white/20 object-cover" /> : <span className="grid h-8 w-8 shrink-0 place-items-center rounded-full bg-[#a4edbd] text-xs font-extrabold text-[#103b28]">{user.name.trim().charAt(0).toUpperCase()}</span>}
                  <span className="hidden max-w-28 truncate text-sm font-bold md:block">{user.name}</span>
                  <Icon name="chevron" className="h-4 w-4 opacity-70" />
                </button>
                {userMenuOpen && <>
                  <div className="fixed inset-0 z-40" onClick={() => setUserMenuOpen(false)} />
                  <div role="menu" className="absolute right-0 top-full z-50 mt-2 w-64 max-w-[calc(100vw-1rem)] rounded-2xl border border-[#e2e9e3] bg-white p-2 text-[#172b23] shadow-2xl">
                    <div className="border-b border-[#edf1ee] px-3 pb-2.5 pt-1.5">
                      <p className="truncate text-sm font-extrabold">{user.name}</p>
                      <p className="truncate text-xs text-[#65766c]">{user.email || user.phone || "CommuteCircle member"}</p>
                    </div>
                    <button role="menuitem" onClick={() => navigate("dashboard")} className="usermenu-link mt-1"><Icon name="message" className="h-4 w-4" />My rides</button>
                    <button role="menuitem" onClick={() => navigate("profile")} className="usermenu-link"><Icon name="users" className="h-4 w-4" />Profile</button>
                    {user.role === "admin" && <button role="menuitem" onClick={() => navigate("admin")} className="usermenu-link"><Icon name="shield" className="h-4 w-4" />Admin</button>}
                    <button role="menuitem" onClick={logout} className="usermenu-link mt-1 border-t border-[#edf1ee] pt-2.5 text-[#a3283a]"><Icon name="logout" className="h-4 w-4" />Log out</button>
                  </div>
                </>}
              </div>
            ) : (
              <div className="hidden items-center gap-2 sm:flex">
                <button onClick={() => openAuth("login")} className="btn btn-sm border border-white/20 text-white hover:bg-white/10">Sign in</button>
                <button onClick={() => openAuth("register")} className="btn btn-sm bg-[#a4edbd] font-bold text-[#103b28] hover:bg-[#bcf4cd]">Create account</button>
              </div>
            )}
            <button type="button" aria-label={mobileMenuOpen ? "Close navigation" : "Open navigation"} aria-expanded={mobileMenuOpen} onClick={() => setMobileMenuOpen(!mobileMenuOpen)} className="grid h-10 w-10 place-items-center rounded-xl border border-white/15 text-white transition hover:bg-white/10 lg:hidden">
              <Icon name={mobileMenuOpen ? "close" : "menu"} />
            </button>
          </div>
        </nav>
        {mobileMenuOpen && <div className="border-t border-white/10 bg-[#0b1d16] px-4 pb-4 pt-2 lg:hidden">
          <div className="mx-auto flex max-w-7xl flex-col gap-1 text-sm font-semibold text-[#d4e0d8]">
            <button onClick={goHome} className="mobile-nav-link">Home</button>
            <button onClick={() => navigate("find")} className="mobile-nav-link"><Icon name="route" className="h-4 w-4" />Find a ride</button>
            <button onClick={() => navigate("offer")} className="mobile-nav-link"><Icon name="car" className="h-4 w-4" />Offer a ride</button>
            {user && <>
              <button onClick={() => navigate("dashboard")} className="mobile-nav-link"><Icon name="message" className="h-4 w-4" />My rides</button>
              <button onClick={() => navigate("profile")} className="mobile-nav-link"><Icon name="users" className="h-4 w-4" />Profile</button>
              {user.role === "admin" && <button onClick={() => navigate("admin")} className="mobile-nav-link"><Icon name="shield" className="h-4 w-4" />Admin</button>}
              <button onClick={logout} className="mobile-nav-link text-[#ffb4bd]"><Icon name="logout" className="h-4 w-4" />Log out</button>
            </>}
            {!user && <div className="mt-2 flex flex-col gap-2 sm:flex-row">
              <button onClick={() => { setMobileMenuOpen(false); openAuth("login"); }} className="btn btn-sm border border-white/20 text-white">Sign in</button>
              <button onClick={() => { setMobileMenuOpen(false); openAuth("register"); }} className="btn btn-sm bg-[#a4edbd] font-bold text-[#103b28]">Create account</button>
            </div>}
          </div>
        </div>}
      </header>

      {notice && <div className="toast-viewport">
        <div key={notice.id} role={notice.tone === "error" ? "alert" : "status"} className={`toast ${notice.tone === "error" ? "toast-error" : notice.tone === "info" ? "toast-info" : "toast-success"}`}>
          <span className="toast-icon" aria-hidden="true"><Icon name={notice.tone === "error" ? "alert" : notice.tone === "info" ? "bell" : "check"} className="h-4 w-4" /></span>
          <span className="min-w-0 flex-1 text-sm font-semibold leading-5">{notice.text}</span>
          <button type="button" aria-label="Dismiss message" onClick={() => setNotice(null)} className="-my-1 grid h-9 w-9 shrink-0 place-items-center rounded-lg opacity-70 transition hover:bg-black/5 hover:opacity-100"><Icon name="close" className="h-4 w-4" /></button>
        </div>
      </div>}

      {page === "home" && <Home navigate={navigate} />}
      {page === "find" && <FindRide user={user} setMessage={setMessage} navigate={navigate} openAuth={openAuth} preset={searchPreset} />}
      {page === "offer" && <OfferRide user={user} setMessage={setMessage} navigate={navigate} />}
      {page === "dashboard" && <Dashboard setMessage={setMessage} navigate={navigate} />}
      {page === "profile" && <Profile user={user} setUser={setUser} setMessage={setMessage} initialTab={profileTab} />}
      {page === "admin" && <Admin setMessage={setMessage} />}

      <footer className="site-footer mt-auto bg-[#10291f] text-white">
        <div className="mx-auto grid max-w-7xl gap-10 px-5 py-12 sm:px-6 md:grid-cols-[1.3fr_0.8fr_1fr] md:py-14">
          <div>
            <div className="flex items-center gap-3 text-lg font-extrabold"><span className="grid h-10 w-10 place-items-center rounded-2xl bg-white/10 text-[#a6e5bb]"><Icon name="route" /></span><span>Commute<span className="text-[#8fe2ae]">Circle</span></span></div>
            <p className="mt-4 max-w-sm text-sm leading-6 text-[#c5d5ca]">A better everyday commute starts with a trusted ride and a little company along the way.</p>
            <p className="mt-4 flex items-center gap-2 text-xs font-semibold text-[#a6e5bb]"><Icon name="pin" className="h-4 w-4" /> Delhi NCR · India</p>
          </div>
          <div>
            <h2 className="text-sm font-bold uppercase tracking-[0.14em] text-[#a6e5bb]">Explore</h2>
            <div className="mt-4 grid justify-items-start gap-3 text-sm text-[#e2ebe5]">
              <button onClick={() => navigate("find")} className="footer-link">Find a ride</button>
              <button onClick={() => navigate("offer")} className="footer-link">Offer a ride</button>
              <button onClick={() => user ? navigate("profile") : openAuth("register")} className="footer-link">{user ? "Your profile" : "Create an account"}</button>
            </div>
          </div>
          <div>
            <h2 className="text-sm font-bold uppercase tracking-[0.14em] text-[#a6e5bb]">Built around trust</h2>
            <p className="mt-4 text-sm leading-6 text-[#c5d5ca]">Verified workplaces, reviewed driver documents, and precise pickup details shared only after a booking is accepted.</p>
            <a className="mt-4 inline-block text-xs text-[#b8c9bf] underline decoration-white/30 underline-offset-4 hover:text-white" href="https://unsplash.com/license" target="_blank" rel="noreferrer">Photo credits · Unsplash</a>
          </div>
        </div>
        <div className="border-t border-white/10">
          <div className="mx-auto flex max-w-7xl flex-col gap-2 px-5 py-4 text-xs text-[#b8c9bf] sm:flex-row sm:items-center sm:justify-between sm:px-6">
            <span>© {new Date().getFullYear()} CommuteCircle</span>
            <span>Share the journey. Make the everyday lighter.</span>
          </div>
        </div>
      </footer>

      {authOpen && (
        <div className="fixed inset-0 z-50 grid items-start overflow-y-auto bg-slate-950/60 px-4 py-4 backdrop-blur-sm sm:place-items-center sm:py-8" onMouseDown={(event) => { if (event.target === event.currentTarget) closeAuth(); }}>
          <form noValidate role="dialog" aria-modal="true" aria-labelledby="auth-dialog-title" onSubmit={authMode === "register" ? createAccount : authenticate} className="my-auto max-h-[calc(100dvh-2rem)] w-full max-w-md overflow-y-auto rounded-3xl bg-white p-5 shadow-2xl sm:p-8">
            <div className="mb-6 flex items-center justify-between gap-3">
              <div><p className="text-xs font-bold uppercase tracking-[0.2em] text-emerald-700">CommuteCircle</p><h2 id="auth-dialog-title" className="mt-2 text-2xl font-bold">{authMode === "login" ? "Welcome back" : "Create your account"}</h2></div>
              <button type="button" aria-label="Close dialog" onClick={closeAuth} className="grid h-11 w-11 shrink-0 place-items-center rounded-full text-slate-400 hover:bg-slate-100 hover:text-slate-700"><Icon name="close" /></button>
            </div>
            <div className="segmented mb-5 grid w-full grid-cols-2" role="tablist" aria-label="Account access">
              <button type="button" role="tab" aria-selected={authMode === "login"} onClick={() => { if (authMode !== "login") openAuth("login"); }} className={`segmented-item justify-center ${authMode === "login" ? "segmented-item-active" : ""}`}>Sign in</button>
              <button type="button" role="tab" aria-selected={authMode === "register"} onClick={() => { if (authMode !== "register") openAuth("register"); }} className={`segmented-item justify-center ${authMode === "register" ? "segmented-item-active" : ""}`}>Create account</button>
            </div>
            {authError && <p role="alert" className="mb-4 flex items-start gap-2 rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm font-semibold text-rose-800"><Icon name="alert" className="mt-0.5 h-4 w-4 shrink-0" />{authError}</p>}
            {authMode === "register" && <>
              <label className="block text-sm font-semibold">Full name
                <input name="name" autoComplete="name" autoFocus aria-invalid={!!authFieldErrors.name} aria-describedby={authFieldErrors.name ? "signup-name-error" : undefined} value={signupName} onChange={(event) => { setSignupName(event.target.value); clearAuthFieldError("name"); }} placeholder="Your full name" className={`input mt-2 ${authFieldErrors.name ? "input-error" : ""}`} />
              </label>
              <FieldError id="signup-name-error" message={authFieldErrors.name} />
              <label className="mt-4 block text-sm font-semibold">Mobile number
                <div className={`input mt-2 flex items-center gap-3 ${authFieldErrors.phone ? "input-error" : ""}`}>
                  <span className="border-r border-slate-200 pr-3 text-slate-600">+91</span>
                  <input name="phone" type="tel" inputMode="numeric" autoComplete="tel-national" placeholder="10-digit mobile number" maxLength={10} aria-label="10-digit mobile number" aria-invalid={!!authFieldErrors.phone} aria-describedby={authFieldErrors.phone ? "signup-phone-error" : undefined} value={signupPhone} onChange={(event) => {
                    const phone = event.target.value.replace(/\D/g, "").slice(0, 10);
                    setSignupPhone(phone);
                    clearAuthFieldError("phone");
                    setOtpError("");
                    if (phone !== signupPhone) {
                      setOtpChallenge(null);
                      setResendSeconds(0);
                      setSignupCode("");
                      setVerifiedSignupPhone("");
                    }
                  }} className="min-w-0 flex-1 border-0 bg-transparent p-0 outline-none focus:ring-0" />
                </div>
                <span className="mt-1 block text-xs font-normal text-slate-500">Enter your 10-digit Indian mobile number. We’ll send a verification code by SMS.</span>
              </label>
              <FieldError id="signup-phone-error" message={authFieldErrors.phone} />
              <button type="button" disabled={authLoading || !!otpChallenge} onClick={sendSignupCode} className="btn btn-soft btn-sm mt-3">
                {otpChallenge ? "OTP sent" : authLoading ? "Sending OTP..." : "Send OTP"}
              </button>
              {otpChallenge && <>
                {verifiedSignupPhone === signupPhone ? <p role="status" className="mt-3 flex items-center gap-2 rounded-lg bg-emerald-50 px-3 py-2 text-sm font-semibold text-emerald-800"><Icon name="check" className="h-4 w-4" />Mobile number verified</p> : <>
                  <p className="mt-3 text-sm text-slate-600">Enter the 6-digit code sent to +91 {signupPhone}. It expires in 5 minutes.</p>
                  {otpChallenge.dev_code && <p className="mt-2 rounded-lg bg-amber-50 px-3 py-2 text-sm text-amber-900">Local development code: <strong>{otpChallenge.dev_code}</strong></p>}
                  <div className="mt-3 flex gap-2">
                    <input name="signup-code" inputMode="numeric" autoComplete="one-time-code" maxLength={6} value={signupCode} onChange={(event) => { setSignupCode(event.target.value.replace(/\D/g, "").slice(0, 6)); setOtpError(""); }} placeholder="6-digit code" aria-label="SMS verification code" aria-invalid={!!otpError} aria-describedby={otpError ? "signup-otp-error" : undefined} className={`input min-w-0 text-center tracking-[0.3em] ${otpError ? "input-error" : ""}`} />
                    <button type="button" disabled={authLoading || signupCode.length !== 6} onClick={verifySignup} className="btn btn-emerald btn-sm shrink-0">
                      {authLoading ? "Verifying..." : "Verify OTP"}
                    </button>
                  </div>
                  <FieldError id="signup-otp-error" message={otpError} />
                  <button type="button" disabled={authLoading || resendSeconds > 0} onClick={resendSignupCode} className="mt-3 min-h-10 text-sm font-semibold text-emerald-700 disabled:opacity-50">{resendSeconds > 0 ? `Resend code in ${resendSeconds}s` : "Resend OTP"}</button>
                </>}
              </>}
              <label className="mt-4 block text-sm font-semibold">Company
                <input name="company" list="signup-companies" autoComplete="organization" aria-invalid={!!authFieldErrors.company} aria-describedby={authFieldErrors.company ? "signup-company-error" : undefined} value={signupCompany} onChange={(event) => { setSignupCompany(event.target.value); clearAuthFieldError("company"); }} placeholder="Select your company or type its name" className={`input mt-2 ${authFieldErrors.company ? "input-error" : ""}`} />
                <datalist id="signup-companies">{companies.map((company) => <option key={company.name} value={company.name} />)}</datalist>
                <span className="mt-1 block text-xs font-normal text-slate-500">Choose from the list or type your company name. Drivers must verify their work email.</span>
              </label>
              <FieldError id="signup-company-error" message={authFieldErrors.company} />
              <label className="mt-4 block text-sm font-semibold">Email address <span className="font-normal text-slate-500">(optional)</span>
                <input name="email" type="email" autoComplete="email" inputMode="email" aria-invalid={!!authFieldErrors.email} aria-describedby={authFieldErrors.email ? "signup-email-error" : undefined} value={signupEmail} onChange={(event) => { setSignupEmail(event.target.value); clearAuthFieldError("email"); }} placeholder="name@example.com" className={`input mt-2 ${authFieldErrors.email ? "input-error" : ""}`} />
                <span className="mt-1 block text-xs font-normal text-slate-500">You can add an email later. Email verification is optional.</span>
              </label>
              <FieldError id="signup-email-error" message={authFieldErrors.email} />
              <label className="mt-4 flex items-start gap-3 rounded-xl border border-[#dce6df] bg-[#f7faf8] p-3 text-sm font-semibold">
                <input type="checkbox" checked={signupWantsDriver} onChange={(event) => setSignupWantsDriver(event.target.checked)} className="mt-0.5 h-4 w-4 accent-[#16845c]" />
                <span>I also want to offer rides as a driver
                  <span className="mt-1 block text-xs font-normal text-slate-500">You will add your vehicle and driving licence after signup. Workplace verification is required.</span>
                </span>
              </label>
            </>}
            {authMode === "login" && <>
              <label className="block text-sm font-semibold">Phone number or email
                <input name="identifier" autoComplete="username" autoFocus aria-invalid={!!authFieldErrors.identifier} aria-describedby={authFieldErrors.identifier ? "login-identifier-error" : undefined} onChange={() => clearAuthFieldError("identifier")} placeholder="e.g. 9876543210 or name@company.com" className={`input mt-2 ${authFieldErrors.identifier ? "input-error" : ""}`} />
              </label>
              <FieldError id="login-identifier-error" message={authFieldErrors.identifier} />
            </>}
            <label className="mt-4 block text-sm font-semibold">Password
              <span className="relative mt-2 block">
                <input name="password" type={showPassword ? "text" : "password"} autoComplete={authMode === "login" ? "current-password" : "new-password"} maxLength={128} required aria-invalid={!!authFieldErrors.password} aria-describedby={authFieldErrors.password ? "auth-password-error" : undefined} value={authPassword} onChange={(event) => { setAuthPassword(event.target.value); clearAuthFieldError("password"); }} className={`input pr-16 ${authFieldErrors.password ? "input-error" : ""}`} />
                <button type="button" onClick={() => setShowPassword((value) => !value)} aria-label={showPassword ? "Hide password" : "Show password"} className="absolute right-2 top-1/2 min-h-9 -translate-y-1/2 rounded-lg px-2.5 py-1 text-xs font-bold text-[#126b4b] transition hover:bg-[#eef7f1]">{showPassword ? "Hide" : "Show"}</button>
              </span>
            </label>
            <FieldError id="auth-password-error" message={authFieldErrors.password} />
            {authMode === "register" && <ul aria-label="Password requirements" aria-live="polite" className="mt-2 grid gap-1 text-xs">
              {passwordRequirements.map((requirement) => <li key={requirement.label} className={requirement.met ? "font-medium text-emerald-700" : "text-slate-500"}>
                <span aria-hidden="true" className="mr-2">{requirement.met ? "✓" : "○"}</span>{requirement.label}
              </li>)}
            </ul>}
            <button disabled={authLoading} className="btn btn-emerald mt-6 w-full py-3">
              {authLoading ? (authMode === "login" ? "Signing in..." : "Creating account...") : authMode === "login" ? "Sign in" : "Create account"}
            </button>
            {authMode === "register" && <p className="mt-4 text-center text-xs leading-5 text-slate-500">You will add your vehicle and driving licence after signup. Workplace verification is needed before you book or offer rides.</p>}
          </form>
        </div>
      )}
    </div>
  );
}

function Home({ navigate }: { navigate: (page: Page, preset?: SearchPreset) => void }) {
  const [from, setFrom] = useState("");
  const [to, setTo] = useState("");
  const allPlaces = useMemo(() => Array.from(new Set(locationGroups.flatMap((group) => group.places))), []);

  function searchFromHero(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    navigate("find", { origin: from.trim(), destination: to.trim() });
  }

  return (
    <main>
      <section className="hero-shell text-white">
        <div className="relative z-10 mx-auto grid max-w-7xl items-center gap-12 px-5 py-14 sm:px-6 md:grid-cols-[1fr_1.05fr] md:gap-10 md:py-20 lg:py-24">
          <div className="max-w-2xl">
            <p className="inline-flex items-center gap-2 rounded-full border border-white/15 bg-white/[0.07] px-3.5 py-2 text-xs font-bold uppercase tracking-[0.16em] text-[#b3ebc3]"><span className="h-2 w-2 rounded-full bg-[#6bdf9c]" /> For the way Delhi NCR moves</p>
            <h1 className="mt-7 text-[2.6rem] font-extrabold leading-[1.06] tracking-[-0.045em] sm:text-5xl md:text-[4rem] lg:text-[4.5rem]">Better commutes<br />happen <span className="text-[#8fe2ae]">together.</span></h1>
            <p className="mt-6 max-w-xl text-base leading-7 text-[#d4e0d8] sm:text-lg sm:leading-8">Find a trusted carpool or two-wheeler ride with people travelling your way. Less time going solo, more room for a good day.</p>
            <div className="mt-8 flex flex-wrap gap-3">
              <button onClick={() => navigate("find")} className="btn btn-lg border-0 bg-[#a4edbd] font-bold text-[#103b28] shadow-lg shadow-black/10 hover:bg-[#bcf4cd]">Find a ride <Icon name="arrow" className="h-4 w-4" /></button>
              <button onClick={() => navigate("offer")} className="btn btn-lg border border-white/25 bg-white/[0.06] font-bold text-white hover:bg-white/10"><Icon name="car" className="h-5 w-5" /> Offer a seat</button>
            </div>
            <form onSubmit={searchFromHero} aria-label="Quick ride search" className="mt-8 flex flex-col gap-2 rounded-2xl border border-white/15 bg-white/[0.07] p-2 backdrop-blur sm:flex-row sm:items-center">
              <label htmlFor="hero-from" className="sr-only">Pickup place</label>
              <div className="flex min-w-0 flex-1 items-center gap-2 rounded-xl bg-white px-3">
                <Icon name="pin" className="h-4 w-4 shrink-0 text-[#16845c]" />
                <input id="hero-from" name="hero-from" list="hero-places" value={from} onChange={(event) => setFrom(event.target.value)} placeholder="From: e.g. Dwarka Sector 21" autoComplete="off" className="min-h-11 w-full min-w-0 bg-transparent text-sm font-semibold text-[#172b23] outline-none placeholder:font-normal placeholder:text-[#7a8b82]" />
              </div>
              <label htmlFor="hero-to" className="sr-only">Destination place</label>
              <div className="flex min-w-0 flex-1 items-center gap-2 rounded-xl bg-white px-3">
                <Icon name="route" className="h-4 w-4 shrink-0 text-[#16845c]" />
                <input id="hero-to" name="hero-to" list="hero-places" value={to} onChange={(event) => setTo(event.target.value)} placeholder="To: e.g. Cyber City" autoComplete="off" className="min-h-11 w-full min-w-0 bg-transparent text-sm font-semibold text-[#172b23] outline-none placeholder:font-normal placeholder:text-[#7a8b82]" />
              </div>
              <button className="btn bg-[#a4edbd] font-bold text-[#103b28] hover:bg-[#bcf4cd] sm:shrink-0"><Icon name="route" className="h-4 w-4" />Search rides</button>
              <datalist id="hero-places">{allPlaces.map((place) => <option key={place} value={place} />)}</datalist>
            </form>
            <div className="mt-6 flex flex-wrap gap-x-5 gap-y-3 text-sm text-[#d0ddd5]">
              <span className="inline-flex items-center gap-2"><Icon name="shield" className="h-4 w-4 text-[#8fe2ae]" /> Reviewed drivers</span>
              <span className="inline-flex items-center gap-2"><Icon name="route" className="h-4 w-4 text-[#8fe2ae]" /> Local routes</span>
              <span className="inline-flex items-center gap-2"><Icon name="scooter" className="h-4 w-4 text-[#8fe2ae]" /> Cars and two-wheelers</span>
            </div>
          </div>
          <div className="mx-auto w-full max-w-[600px] md:ml-auto">
            <figure className="hero-photo relative overflow-hidden rounded-[2rem] shadow-2xl shadow-black/30">
              <img src="/images/commute-hero.jpg" alt="Driver heading to work at dusk" fetchPriority="high" className="h-[260px] w-full object-cover sm:h-[340px] lg:h-[380px]" />
              <div className="absolute inset-0 bg-gradient-to-t from-[#08170f]/90 via-[#08170f]/25 to-transparent" />
              <figcaption className="absolute inset-x-0 bottom-0 p-6 sm:p-8">
                <span className="inline-flex items-center gap-2 rounded-full border border-white/20 bg-black/30 px-3 py-1.5 text-xs font-semibold text-white backdrop-blur"><Icon name="pin" className="h-4 w-4 text-[#a6e5bb]" /> Across Delhi NCR</span>
                <h2 className="mt-3 max-w-md text-2xl font-bold leading-tight text-white sm:text-3xl">Same direction.<br />A better ride.</h2>
                <p className="mt-2 max-w-sm text-sm leading-6 text-white/85">Choose your route, check the details, and request a seat when it feels right.</p>
              </figcaption>
            </figure>
            <div className="ride-photo-card mt-4 grid gap-3 sm:grid-cols-2">
              <div className="ride-photo-tile flex items-center gap-3 rounded-2xl p-3">
                <img src="/images/commute-car.jpg" alt="Black sedan driving on a highway at dusk" loading="lazy" className="h-16 w-20 shrink-0 rounded-xl border border-white/10 object-cover" />
                <div className="min-w-0">
                  <p className="inline-flex items-center gap-1.5 text-[11px] font-bold uppercase tracking-wider text-[#8fe2ae]"><Icon name="car" className="h-4 w-4" /> Four-wheeler</p>
                  <p className="mt-1 text-sm font-bold leading-snug text-white">Carpool to work</p>
                  <p className="mt-0.5 text-xs text-[#b9cdc0]">4, 6, or 7 seats</p>
                </div>
              </div>
              <div className="ride-photo-tile flex items-center gap-3 rounded-2xl p-3">
                <img src="/images/commute-bike.jpg" alt="Motorcycle parked against a tiled wall" loading="lazy" className="h-16 w-20 shrink-0 rounded-xl border border-white/10 object-cover" />
                <div className="min-w-0">
                  <p className="inline-flex items-center gap-1.5 text-[11px] font-bold uppercase tracking-wider text-[#8fe2ae]"><Icon name="scooter" className="h-4 w-4" /> Two-wheeler</p>
                  <p className="mt-1 text-sm font-bold leading-snug text-white">A lighter ride</p>
                  <p className="mt-0.5 text-xs text-[#b9cdc0]">Quick and easy</p>
                </div>
              </div>
            </div>
          </div>
        </div>
      </section>

      <section className="mx-auto w-full max-w-7xl px-5 py-16 sm:px-6 md:py-20">
        <div className="mx-auto max-w-2xl text-center"><p className="eyebrow">Commute with confidence</p><h2 className="mt-3 text-3xl font-extrabold tracking-tight sm:text-4xl">A better everyday ride.</h2><p className="mt-3 leading-7 text-[#65766d]">The useful details up front, your choice at every step, and trust built into how rides are shared.</p></div>
        <div className="mt-10 grid gap-5 md:grid-cols-3">
          {[
            { icon: "shield" as const, title: "Safety comes first", text: "Phone-verified accounts, workplace review, and driving-licence checks help make your ride community more trustworthy." },
            { icon: "route" as const, title: "Find your way", text: "Search practical routes across Delhi, Noida, Gurugram, Faridabad, Ghaziabad, and nearby NCR towns." },
            { icon: "car" as const, title: "Your seat, your call", text: "Review departure and seat details before requesting. Precise pickup information is shared only after acceptance." },
          ].map(({ icon, title, text }) =>
            <article key={title} className="soft-card card p-6 sm:p-7"><span className="grid h-12 w-12 place-items-center rounded-2xl bg-[#e8f4eb] text-[#16845c]"><Icon name={icon} className="h-6 w-6" /></span><h3 className="mt-5 text-lg font-extrabold">{title}</h3><p className="mt-2 leading-6 text-[#65766d]">{text}</p></article>
          )}
        </div>
      </section>

      <section className="border-y border-[#e2e9e3] bg-white">
        <div className="mx-auto max-w-7xl px-5 py-14 sm:px-6 md:py-16">
          <div className="mx-auto max-w-2xl text-center"><p className="eyebrow">How it works</p><h2 className="mt-3 text-3xl font-extrabold tracking-tight">Three steps to a shared ride.</h2></div>
          <ol className="mt-10 grid gap-5 md:grid-cols-3">
            {[
              { step: "1", title: "Create your account", text: "Sign up with your mobile number and verify it with a one-time code." },
              { step: "2", title: "Find or offer a ride", text: "Search by route and time, or register your vehicle to offer spare seats." },
              { step: "3", title: "Confirm and go", text: "Accept the booking, agree on pickup and fare in chat, and travel together." },
            ].map(({ step, title, text }) =>
              <li key={step} className="relative rounded-2xl border border-[#e2e9e3] bg-[#fbfcfa] p-6">
                <span className="grid h-10 w-10 place-items-center rounded-xl bg-[#153f2f] text-sm font-extrabold text-[#a4edbd]">{step}</span>
                <h3 className="mt-4 text-lg font-extrabold">{title}</h3>
                <p className="mt-2 text-sm leading-6 text-[#65766d]">{text}</p>
              </li>
            )}
          </ol>
          <div className="mt-10">
            <p className="text-xs font-bold uppercase tracking-[0.16em] text-[#70837a]">Popular routes</p>
            <div className="mt-3 flex flex-wrap gap-2.5">
              {popularRoutes.map((route) => (
                <button key={`${route.origin}-${route.destination}`} onClick={() => navigate("find", route)} className="inline-flex items-center gap-2 rounded-full border border-[#dce6df] bg-white px-4 py-2 text-sm font-semibold text-[#31443a] transition hover:border-[#16845c] hover:bg-[#f1f8f3] hover:text-[#126b4b]">
                  {route.origin} <Icon name="arrow" className="h-3.5 w-3.5" /> {route.destination}
                </button>
              ))}
            </div>
          </div>
        </div>
      </section>

      <section className="mx-auto w-full max-w-7xl px-5 py-16 sm:px-6 md:py-20">
        <div className="grid gap-10 md:grid-cols-[1fr_1fr] md:items-center">
          <div>
            <p className="eyebrow">Made for the region</p>
            <h2 className="mt-3 text-3xl font-extrabold tracking-tight">Your NCR, connected.</h2>
            <p className="mt-3 max-w-md leading-7 text-[#65766d]">From metro stops to office districts, choose a familiar pickup or enter a nearby landmark.</p>
            <div className="mt-6 grid grid-cols-2 gap-3 sm:grid-cols-3">
              {["Delhi", "Noida", "Gurugram", "Faridabad", "Ghaziabad", "Greater Noida"].map((city) => <div key={city} className="flex items-center gap-2.5 rounded-xl border border-[#e3ebe5] bg-white px-3 py-3"><span className="grid h-8 w-8 shrink-0 place-items-center rounded-lg bg-[#e9f4ec] text-[#16845c]"><Icon name="pin" className="h-4 w-4" /></span><span className="text-sm font-bold text-[#283c32]">{city}</span></div>)}
            </div>
            <button onClick={() => navigate("find")} className="btn btn-primary mt-6">Explore local rides <Icon name="arrow" className="h-4 w-4" /></button>
          </div>
          <figure className="relative overflow-hidden rounded-[2rem] shadow-xl shadow-black/10">
            <img src="/images/commute-city.jpg" alt="Auto-rickshaws on a wide Delhi road near Rashtrapati Bhavan" loading="lazy" className="h-[300px] w-full object-cover sm:h-[360px]" />
            <figcaption className="absolute inset-x-4 bottom-4 rounded-2xl bg-white/95 px-4 py-3 text-xs font-semibold text-[#31443a] shadow-lg backdrop-blur sm:inset-x-6 sm:bottom-6">
              Everyday routes across Delhi, Noida, Gurugram, Faridabad and Ghaziabad.
            </figcaption>
          </figure>
        </div>
      </section>

      <section className="mx-auto w-full max-w-7xl px-5 pb-16 sm:px-6 md:pb-20">
        <div className="flex flex-col justify-between gap-3 sm:flex-row sm:items-end"><div><p className="eyebrow">Choose your ride</p><h2 className="mt-3 text-3xl font-extrabold tracking-tight">Two ways to share the road.</h2></div><p className="max-w-md text-sm leading-6 text-[#65766d]">Driver onboarding includes vehicle details and a private licence review. Passenger capacity depends on the selected vehicle.</p></div>
        <div className="mt-8 grid gap-5 md:grid-cols-2">
          <article className="ride-type-card group overflow-hidden rounded-3xl border border-[#e2e9e3] bg-white">
            <img src="/images/commute-car.jpg" alt="Black sedan driving on a highway at dusk" loading="lazy" className="h-52 w-full object-cover transition duration-500 group-hover:scale-[1.02] sm:h-64" />
            <div className="flex items-start gap-4 p-5 sm:p-6"><span className="grid h-12 w-12 shrink-0 place-items-center rounded-2xl bg-[#e8f4eb] text-[#16845c]"><Icon name="car" className="h-6 w-6" /></span><div><h3 className="text-lg font-extrabold">Four-wheelers</h3><p className="mt-1 text-sm leading-6 text-[#65766d]">Choose an approved vehicle with 4, 6, or 7 passenger seats.</p></div></div>
          </article>
          <article className="ride-type-card group overflow-hidden rounded-3xl border border-[#e2e9e3] bg-white">
            <img src="/images/commute-two-wheeler.jpg" alt="Motorcyclist riding on a highway at sunset" loading="lazy" className="h-52 w-full object-cover object-center transition duration-500 group-hover:scale-[1.02] sm:h-64" />
            <div className="flex items-start gap-4 p-5 sm:p-6"><span className="grid h-12 w-12 shrink-0 place-items-center rounded-2xl bg-[#e8f4eb] text-[#16845c]"><Icon name="scooter" className="h-6 w-6" /></span><div><h3 className="text-lg font-extrabold">Two-wheelers</h3><p className="mt-1 text-sm leading-6 text-[#65766d]">Share a two-wheeler ride with the approved two-seat capacity.</p></div></div>
          </article>
        </div>
      </section>

      <section className="mx-auto w-full max-w-7xl px-5 pb-16 sm:px-6 md:pb-20">
        <div className="overflow-hidden rounded-[2rem] bg-[#10291f] px-6 py-10 text-white sm:px-10 md:flex md:items-center md:justify-between md:gap-8">
          <div>
            <p className="text-xs font-bold uppercase tracking-[0.18em] text-[#8fe2ae]">Ready when you are</p>
            <h2 className="mt-3 text-2xl font-extrabold tracking-tight sm:text-3xl">Share your next commute.</h2>
            <p className="mt-2 max-w-lg text-sm leading-6 text-[#c5d5ca]">Find a seat on a route you already take, or offer one to a verified neighbour from your workplace.</p>
          </div>
          <div className="mt-6 flex flex-wrap gap-3 md:mt-0 md:shrink-0">
            <button onClick={() => navigate("find")} className="btn bg-[#a4edbd] font-bold text-[#103b28] hover:bg-[#bcf4cd]">Find a ride</button>
            <button onClick={() => navigate("offer")} className="btn border border-white/25 text-white hover:bg-white/10">Offer a seat</button>
          </div>
        </div>
      </section>
    </main>
  );
}

function LocationInput({
  name,
  label,
  value,
  onChange,
  required = false,
  placeholder = "Choose or type a place",
  error,
}: {
  name: string;
  label: string;
  value: string;
  onChange: (value: string) => void;
  required?: boolean;
  placeholder?: string;
  error?: string;
}) {
  const [open, setOpen] = useState(false);
  const [activeIndex, setActiveIndex] = useState(0);
  const listId = `${name}-locations`;
  const matches = locationGroups.map((group) => ({
    ...group,
    places: group.places.filter((place) => !value || place.toLowerCase().includes(value.toLowerCase())),
  })).filter((group) => group.places.length > 0);
  const options = matches.flatMap((group) => group.places.map((place) => ({ city: group.city, place })));
  function choose(place: string) {
    onChange(place);
    setOpen(false);
  }

  return (
    <div className="relative">
      <label htmlFor={`${name}-input`} className="mb-2 inline-flex items-center gap-1.5 text-sm font-semibold text-[#31443a]"><Icon name="pin" className="h-4 w-4 text-[#16845c]" />{label}</label>
      <input
        id={`${name}-input`}
        name={name}
        value={value}
        required={required}
        autoComplete="off"
        role="combobox"
        aria-autocomplete="list"
        aria-expanded={open}
        aria-controls={listId}
        aria-activedescendant={open && options[activeIndex] ? `${name}-option-${activeIndex}` : undefined}
        aria-invalid={!!error}
        aria-describedby={error ? `${name}-error` : undefined}
        onFocus={() => { setOpen(true); setActiveIndex(0); }}
        onBlur={() => window.setTimeout(() => setOpen(false), 120)}
        onKeyDown={(event) => {
          if (event.key === "Escape") setOpen(false);
          if (event.key === "ArrowDown" && options.length) {
            event.preventDefault();
            setOpen(true);
            setActiveIndex((index) => Math.min(index + 1, options.length - 1));
          }
          if (event.key === "ArrowUp" && options.length) {
            event.preventDefault();
            setActiveIndex((index) => Math.max(index - 1, 0));
          }
          if (event.key === "Enter" && open && options[activeIndex]) {
            event.preventDefault();
            choose(options[activeIndex].place);
          }
        }}
        onChange={(event) => { onChange(event.target.value); setActiveIndex(0); }}
        placeholder={placeholder}
        className={`input ${error ? "input-error" : ""}`}
      />
      <FieldError id={`${name}-error`} message={error} />
      {open && <div id={listId} role="listbox" aria-label={`${label} places`} className="absolute inset-x-0 top-full z-30 mt-2 max-h-72 overflow-y-auto rounded-xl border border-[#dce6df] bg-white p-2 shadow-xl">
        {matches.length ? matches.map((group) => <div key={group.city}>
          <p className="px-3 pb-1 pt-2 text-[11px] font-bold uppercase tracking-wider text-[#819087]">{group.city}</p>
          {group.places.map((place) => {
            const optionIndex = options.findIndex((option) => option.city === group.city && option.place === place);
            return <button
              key={`${group.city}-${place}`}
              id={`${name}-option-${optionIndex}`}
              type="button"
              role="option"
              aria-selected={value === place}
              onMouseDown={(event) => event.preventDefault()}
              onMouseEnter={() => setActiveIndex(optionIndex)}
              onClick={() => choose(place)}
              className={`block w-full rounded-lg px-3 py-2 text-left text-sm ${activeIndex === optionIndex ? "bg-[#eff7f1] text-[#14764e]" : "text-[#31443a] hover:bg-[#eff7f1] hover:text-[#14764e]"}`}
            >{place}</button>;
          })}
        </div>) : <p className="px-3 py-3 text-sm text-[#64766c]">No suggested place found. Your typed location will be used.</p>}
      </div>}
    </div>
  );
}

function VehicleFields({ idPrefix, value, onChange, licenseNumberSet, errors = {} }: {
  idPrefix: string;
  value: VehicleDetails;
  onChange: (patch: Partial<VehicleDetails>) => void;
  licenseNumberSet?: boolean;
  errors?: Partial<Record<keyof VehicleDetails, string>>;
}) {
  const makes = Object.keys(vehicleBrands[value.vehicle_type] ?? {});
  const listedBrand = makes.find((brand) => brand.toLowerCase() === value.make.trim().toLowerCase());
  const models = listedBrand ? vehicleBrands[value.vehicle_type]?.[listedBrand] ?? [] : [];
  return (
    <div className="grid gap-4 sm:grid-cols-2">
      <label className="block text-sm font-semibold">Vehicle type
        <span className="mt-2 flex items-center gap-2">
          <Icon name={value.vehicle_type === "two_wheeler" ? "scooter" : "car"} className="h-5 w-5 shrink-0 text-[#16845c]" />
          <select name="vehicle_type" value={value.vehicle_type} onChange={(event) => {
            const nextType = event.target.value;
            onChange({ vehicle_type: nextType, make: "", model: "", capacity: nextType === "two_wheeler" ? 2 : 4 });
          }} className="input">
            <option value="two_wheeler">Two-wheeler</option>
            <option value="four_wheeler">Four-wheeler</option>
          </select>
        </span>
      </label>
      <label className="block text-sm font-semibold">Brand / company
        <input
          name="make"
          list={`${idPrefix}-makes`}
          maxLength={80}
          value={value.make}
          aria-invalid={!!errors.make}
          aria-describedby={errors.make ? `${idPrefix}-make-error` : undefined}
          onChange={(event) => onChange({ make: event.target.value })}
          placeholder="Select a brand or type it"
          className={`input mt-2 ${errors.make ? "input-error" : ""}`}
        />
        <datalist id={`${idPrefix}-makes`}>{makes.map((make) => <option key={make} value={make} />)}</datalist>
        <span className="mt-1 block text-xs font-normal text-slate-500">
          {value.vehicle_type === "two_wheeler" ? "Choose a bike or scooter company, or type another one." : "Choose a car company, or type another one."}
        </span>
        <FieldError id={`${idPrefix}-make-error`} message={errors.make} />
      </label>
      <label className="block text-sm font-semibold">Model
        <input
          name="model"
          list={`${idPrefix}-models`}
          maxLength={120}
          value={value.model}
          aria-invalid={!!errors.model}
          aria-describedby={errors.model ? `${idPrefix}-model-error` : undefined}
          onChange={(event) => onChange({ model: event.target.value })}
          placeholder={value.make.trim() ? `Select or type a ${listedBrand ?? value.make.trim()} model` : "Type the brand first"}
          className={`input mt-2 ${errors.model ? "input-error" : ""}`}
        />
        <datalist id={`${idPrefix}-models`}>{models.map((model) => <option key={model} value={model} />)}</datalist>
        <span className="mt-1 block text-xs font-normal text-slate-500">
          {models.length ? `${models.length} ${listedBrand} models listed. You can also type another model.` : "Type the model name. Suggestions show for listed brands."}
        </span>
        <FieldError id={`${idPrefix}-model-error`} message={errors.model} />
      </label>
      <label className="block text-sm font-semibold">Colour <span className="font-normal text-slate-500">(optional)</span>
        <input name="color" maxLength={40} value={value.color} onChange={(event) => onChange({ color: event.target.value })} placeholder="e.g. Pearl White" className="input mt-2" />
      </label>
      <label className="block text-sm font-semibold">Registration number
        <input name="registration_number" maxLength={15} value={value.registration_number} aria-invalid={!!errors.registration_number} aria-describedby={errors.registration_number ? `${idPrefix}-reg-error` : undefined} onChange={(event) => onChange({ registration_number: event.target.value.toUpperCase() })} placeholder="e.g. DL 3C AB 1234" autoCapitalize="characters" className={`input mt-2 uppercase ${errors.registration_number ? "input-error" : ""}`} />
        <span className="mt-1 block text-xs font-normal text-slate-500">Use the number on your vehicle RC.</span>
        <FieldError id={`${idPrefix}-reg-error`} message={errors.registration_number} />
      </label>
      <label className="block text-sm font-semibold">Passenger seats
        <select name="capacity" value={value.capacity} onChange={(event) => onChange({ capacity: Number(event.target.value) })} className="input mt-2">
          {(value.vehicle_type === "two_wheeler" ? [2] : [4, 6, 7]).map((option) => <option key={option} value={option}>{option} seats</option>)}
        </select>
        <span className="mt-1 block text-xs font-normal text-slate-500">Two-wheelers allow 2 seats. Four-wheelers allow 4, 6, or 7.</span>
      </label>
      <label className="block text-sm font-semibold">Driving licence number
        <input name="license_number" maxLength={20} value={value.license_number} aria-invalid={!!errors.license_number} aria-describedby={errors.license_number ? `${idPrefix}-licence-error` : undefined} onChange={(event) => onChange({ license_number: event.target.value.toUpperCase() })} placeholder={licenseNumberSet ? "Leave blank to keep current number" : "e.g. DL1420110012345"} autoCapitalize="characters" className={`input mt-2 uppercase ${errors.license_number ? "input-error" : ""}`} />
        <span className="mt-1 block text-xs font-normal text-slate-500">{licenseNumberSet ? "A licence number is already saved. Leave blank to keep it." : "We store only a secure one-way hash. One licence can be used on one account."}</span>
        <FieldError id={`${idPrefix}-licence-error`} message={errors.license_number} />
      </label>
      <label className="block text-sm font-semibold">Licence expiry date
        <input name="license_expiry" type="date" min={todayLocal()} value={value.license_expiry} aria-invalid={!!errors.license_expiry} aria-describedby={errors.license_expiry ? `${idPrefix}-expiry-error` : undefined} onChange={(event) => onChange({ license_expiry: event.target.value })} className={`input mt-2 ${errors.license_expiry ? "input-error" : ""}`} />
        <span className="mt-1 block text-xs font-normal text-slate-500">Your licence must be valid on your travel dates.</span>
        <FieldError id={`${idPrefix}-expiry-error`} message={errors.license_expiry} />
      </label>
    </div>
  );
}

type RideFilters = {
  origin: string;
  destination: string;
  departure_time: string;
  date: string;
  time_from: string;
  time_to: string;
  max_price: string;
  min_seats: string;
  price_type: "all" | "free" | "paid";
};

const emptyRideFilters = (preset: SearchPreset | null = null): RideFilters => ({
  origin: preset?.origin ?? "",
  destination: preset?.destination ?? "",
  departure_time: "",
  date: "",
  time_from: "",
  time_to: "",
  max_price: "",
  min_seats: "",
  price_type: "all",
});

function rideFilterParams(filters: RideFilters) {
  const params = new URLSearchParams();
  if (filters.origin.trim()) params.set("origin", filters.origin.trim());
  if (filters.destination.trim()) params.set("destination", filters.destination.trim());
  if (filters.departure_time) params.set("departure_time", filters.departure_time);
  if (filters.date) params.set("date", filters.date);
  if (filters.date && filters.time_from) params.set("time_from", filters.time_from);
  if (filters.date && filters.time_to) params.set("time_to", filters.time_to);
  if (filters.max_price) params.set("max_price", filters.max_price);
  if (filters.min_seats) params.set("min_seats", filters.min_seats);
  if (filters.price_type !== "all") params.set("price_type", filters.price_type);
  return params;
}

function rideTime(value: string) {
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? 0 : date.getTime();
}

function FindRide({ user, setMessage, navigate, openAuth, preset }: { user: User | null; setMessage: MessageHandler; navigate: (page: Page) => void; openAuth: (mode: "login" | "register") => void; preset: SearchPreset | null }) {
  const [rides, setRides] = useState<Ride[]>([]);
  const [requestedRideIds, setRequestedRideIds] = useState<number[]>([]);
  const [filters, setFilters] = useState<RideFilters>(() => emptyRideFilters(preset));
  const [loading, setLoading] = useState(true);
  const [hasSearched, setHasSearched] = useState(false);
  const [sortBy, setSortBy] = useState<"time" | "price" | "seats">("time");
  const [vehicleFilter, setVehicleFilter] = useState<"all" | "car" | "two_wheeler" | "free">("all");
  const [showMore, setShowMore] = useState(false);
  const [view, setView] = useState<"list" | "map">("list");
  const [selectedRideId, setSelectedRideId] = useState<number | null>(null);
  const [savedSearches, setSavedSearches] = useState<SavedSearch[]>([]);
  const [favouriteRoutes, setFavouriteRoutes] = useState<FavouriteRoute[]>([]);
  const [savingFavourite, setSavingFavourite] = useState(false);
  const [savingSearch, setSavingSearch] = useState(false);
  const [bookingRideId, setBookingRideId] = useState<number | null>(null);
  const [rideErrors, setRideErrors] = useState<{ origin?: string; destination?: string }>({});
  const visibleRides = useMemo(() => {
    const filtered = rides.filter((ride) => {
      if (vehicleFilter === "all") return true;
      if (vehicleFilter === "free") return ride.price_type !== "paid";
      return ride.vehicle_type === vehicleFilter;
    });
    return [...filtered].sort((a, b) => {
      if (sortBy === "price") {
        return (a.price_type === "paid" ? a.price_per_seat ?? 0 : 0) - (b.price_type === "paid" ? b.price_per_seat ?? 0 : 0);
      }
      if (sortBy === "seats") return b.available_seats - a.available_seats;
      return rideTime(a.departure_time) - rideTime(b.departure_time);
    });
  }, [rides, sortBy, vehicleFilter]);
  const filtersActive = rideFilterParams(filters).size > 0;
  const routeReady = filters.origin.trim().length >= 2 && filters.destination.trim().length >= 2
    && filters.origin.trim().toLowerCase() !== filters.destination.trim().toLowerCase();
  const currentFavourite = favouriteRoutes.find((route) =>
    route.origin.toLowerCase() === filters.origin.trim().toLowerCase()
    && route.destination.toLowerCase() === filters.destination.trim().toLowerCase());
  const selectedMapRide = visibleRides.find((ride) => ride.id === selectedRideId) ?? visibleRides[0];

  useEffect(() => {
    const query = rideFilterParams(emptyRideFilters(preset));
    api(`/rides${query.size ? `?${query}` : ""}`)
      .then((results) => { setRides(results); setHasSearched(!!preset); })
      .catch((error) => setMessage(error instanceof Error ? error.message : "Could not load rides", "error"))
      .finally(() => setLoading(false));
    // The mount request applies the preset once; the page remounts for each new preset.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [setMessage]);

  useEffect(() => {
    let active = true;
    if (!user) return;
    api("/saved-searches").then((rows) => { if (active) setSavedSearches(rows); }).catch(() => undefined);
    api("/favourite-routes").then((rows) => { if (active) setFavouriteRoutes(rows); }).catch(() => undefined);
    api("/dashboard").then((result) => {
      if (!active) return;
      const activeRideIds = ((result.bookings ?? []) as { status: string; ride: Ride }[])
        .filter((booking) => ["requested", "accepted"].includes(booking.status))
        .map((booking) => booking.ride.id);
      if (activeRideIds.length) setRequestedRideIds((ids) => Array.from(new Set([...ids, ...activeRideIds])));
    }).catch(() => undefined);
    return () => { active = false; };
  }, [user]);

  async function runSearch(nextFilters: RideFilters) {
    const params = rideFilterParams(nextFilters);
    setLoading(true);
    try {
      setRides(await api(`/rides${params.size ? `?${params}` : ""}`));
      setSelectedRideId(null);
      setHasSearched(params.size > 0);
    } catch (error) { setMessage(error instanceof Error ? error.message : "Search failed", "error"); }
    finally { setLoading(false); }
  }

  async function search(event: FormEvent) {
    event.preventDefault();
    const origin = filters.origin.trim();
    const destination = filters.destination.trim();
    const errors: { origin?: string; destination?: string } = {};
    if (origin.length < 2) errors.origin = "Enter a pickup place (at least 2 characters).";
    if (destination.length < 2) errors.destination = "Enter a destination place (at least 2 characters).";
    if (!errors.origin && !errors.destination && origin.toLowerCase() === destination.toLowerCase()) {
      errors.destination = "Choose a different destination from the pickup place.";
    }
    setRideErrors(errors);
    if (Object.keys(errors).length) return;
    await runSearch(filters);
  }

  function applySavedSearch(saved: SavedSearch) {
    const next = emptyRideFilters();
    next.origin = saved.origin ?? "";
    next.destination = saved.destination ?? "";
    next.max_price = saved.max_price != null ? String(saved.max_price) : "";
    next.min_seats = saved.min_seats != null ? String(saved.min_seats) : "";
    if (saved.departure_time) {
      // Saved clock times apply to the next matching departure: today if still ahead, else tomorrow.
      const now = new Date();
      const [hour, minute] = saved.departure_time.split(":").map(Number);
      const target = new Date(now);
      target.setHours(hour, minute, 0, 0);
      if (target.getTime() <= now.getTime()) target.setDate(target.getDate() + 1);
      next.date = `${target.getFullYear()}-${String(target.getMonth() + 1).padStart(2, "0")}-${String(target.getDate()).padStart(2, "0")}`;
      next.time_from = saved.departure_time;
      setShowMore(true);
    }
    setFilters(next);
    void runSearch(next);
  }

  function applyFavourite(route: FavouriteRoute) {
    const next = { ...emptyRideFilters(), origin: route.origin, destination: route.destination };
    setFilters(next);
    void runSearch(next);
  }

  async function saveSearch() {
    if (!user) { openAuth("login"); return; }
    if (savingSearch) return;
    if (!filters.origin.trim() && !filters.destination.trim()) {
      setMessage("Add a pickup place or a destination to save this search.", "error");
      return;
    }
    setSavingSearch(true);
    try {
      const created = await api("/saved-searches", {
        method: "POST",
        body: JSON.stringify({
          origin: filters.origin.trim() || null,
          destination: filters.destination.trim() || null,
          departure_time: filters.date && filters.time_from ? filters.time_from : null,
          max_price: filters.max_price ? Number(filters.max_price) : null,
          min_seats: filters.min_seats ? Number(filters.min_seats) : null,
        }),
      });
      setSavedSearches((rows) => [created, ...rows]);
      setMessage("Search saved. Open it any time from this page.");
    } catch (error) { setMessage(error instanceof Error ? error.message : "Could not save this search", "error"); }
    finally { setSavingSearch(false); }
  }

  async function removeSavedSearch(id: number) {
    try {
      await api(`/saved-searches/${id}`, { method: "DELETE" });
      setSavedSearches((rows) => rows.filter((row) => row.id !== id));
    } catch (error) { setMessage(error instanceof Error ? error.message : "Could not delete this saved search", "error"); }
  }

  async function toggleFavourite() {
    if (!user) { openAuth("login"); return; }
    if (!routeReady) return;
    setSavingFavourite(true);
    try {
      if (currentFavourite) {
        await api(`/favourite-routes/${currentFavourite.id}`, { method: "DELETE" });
        setFavouriteRoutes((rows) => rows.filter((row) => row.id !== currentFavourite.id));
        setMessage("Route removed from favourites.");
      } else {
        const created = await api("/favourite-routes", {
          method: "POST",
          body: JSON.stringify({ origin: filters.origin.trim(), destination: filters.destination.trim() }),
        });
        setFavouriteRoutes((rows) => [created, ...rows]);
        setMessage("Route saved to favourites.");
      }
    } catch (error) { setMessage(error instanceof Error ? error.message : "Could not update favourites", "error"); }
    finally { setSavingFavourite(false); }
  }

  async function removeFavourite(id: number) {
    try {
      await api(`/favourite-routes/${id}`, { method: "DELETE" });
      setFavouriteRoutes((rows) => rows.filter((row) => row.id !== id));
    } catch (error) { setMessage(error instanceof Error ? error.message : "Could not remove this favourite route", "error"); }
  }

  async function book(id: number) {
    if (!user) { openAuth("login"); return; }
    if (!user.is_verified) {
      setMessage("Complete workplace verification before requesting a ride. We’ve opened your profile.", "info");
      navigate("profile");
      return;
    }
    if (bookingRideId !== null) return;
    setBookingRideId(id);
    try {
      await api(`/rides/${id}/book`, { method: "POST" });
      setRequestedRideIds((ids) => (ids.includes(id) ? ids : [...ids, id]));
      setMessage("Booking request sent. The driver will review your request.");
    } catch (error) {
      const message = error instanceof Error ? error.message : "Booking failed";
      if (/already have an active booking/i.test(message)) {
        setRequestedRideIds((ids) => (ids.includes(id) ? ids : [...ids, id]));
        setMessage("You already have an active request for this ride.", "info");
      } else {
        setMessage(message, "error");
      }
    } finally { setBookingRideId(null); }
  }

  function clearFilters() {
    const next = emptyRideFilters();
    setFilters(next);
    setVehicleFilter("all");
    setSortBy("time");
    setShowMore(false);
    setSelectedRideId(null);
    void runSearch(next);
  }

  return (
    <main className="page-shell max-w-7xl">
      <p className="eyebrow">Delhi NCR rides</p>
      <h1 className="page-title">Find your ride</h1>
      <p className="mt-2 max-w-2xl text-[#64766c]">Choose a popular Delhi NCR pickup and destination, or type another place.</p>
      <form onSubmit={search} noValidate className="card mt-7 grid gap-4 p-5 md:grid-cols-2 lg:grid-cols-[1fr_1fr_1fr_auto]">
        <LocationInput name="origin" label="From" value={filters.origin} error={rideErrors.origin} onChange={(origin) => { setFilters({ ...filters, origin }); setRideErrors((current) => ({ ...current, origin: undefined })); }} required />
        <LocationInput name="destination" label="To" value={filters.destination} error={rideErrors.destination} onChange={(destination) => { setFilters({ ...filters, destination }); setRideErrors((current) => ({ ...current, destination: undefined })); }} required />
        <label className="text-sm font-semibold text-[#31443a]">Departure time
          <input className="input mt-2" type="datetime-local" min={localDateTimeMin()} value={filters.departure_time} onChange={(event) => setFilters({ ...filters, departure_time: event.target.value })} />
          <span className="mt-1 block text-xs font-normal text-[#7a8b82]">We show rides within 30 minutes of this time.</span>
        </label>
        <div className="flex items-end gap-2">
          <button disabled={loading} className="btn btn-primary flex-1 py-3">{loading ? "Searching..." : "Search rides"}</button>
          <button type="button" onClick={clearFilters} disabled={loading} className="btn btn-outline py-3" aria-label="Clear filters and show all rides">Clear</button>
        </div>
      </form>

      <div className="mt-3 flex flex-wrap items-center justify-between gap-2">
        <button type="button" onClick={() => setShowMore((value) => !value)} aria-expanded={showMore} aria-controls="more-ride-filters" className="btn btn-outline btn-sm">
          <Icon name="map" className="h-4 w-4" />{showMore ? "Hide extra filters" : "More filters: date, time, price, seats"}
        </button>
        <div className="flex flex-wrap items-center gap-2">
          <button type="button" onClick={() => void saveSearch()} disabled={loading || savingSearch} className="btn btn-outline btn-sm"><Icon name="bookmark" className="h-4 w-4" />{savingSearch ? "Saving..." : "Save this search"}</button>
          <button type="button" onClick={() => void toggleFavourite()} disabled={!routeReady || savingFavourite} aria-pressed={!!currentFavourite} className={`btn btn-sm ${currentFavourite ? "btn-soft" : "btn-outline"}`}><Icon name="heart" className="h-4 w-4" />{currentFavourite ? "Route in favourites" : "Save route"}</button>
        </div>
      </div>
      {!user && <p className="mt-2 text-xs text-[#7a8b82]">Sign in to save searches and favourite routes.</p>}

      {showMore && <fieldset id="more-ride-filters" className="card mt-3 grid gap-4 p-5 sm:grid-cols-2 lg:grid-cols-3">
        <legend className="sr-only">Extra ride filters</legend>
        <label className="text-sm font-semibold text-[#31443a]">Date
          <input type="date" min={todayLocal()} value={filters.date} onChange={(event) => {
            const date = event.target.value;
            setFilters((current) => ({ ...current, date, ...(date ? {} : { time_from: "", time_to: "" }) }));
          }} className="input mt-2" />
        </label>
        <label className="text-sm font-semibold text-[#31443a]">From time
          <input type="time" value={filters.time_from} disabled={!filters.date} onChange={(event) => setFilters((current) => ({ ...current, time_from: event.target.value }))} className="input mt-2 disabled:bg-[#f1f4f2]" />
        </label>
        <label className="text-sm font-semibold text-[#31443a]">To time
          <input type="time" value={filters.time_to} disabled={!filters.date} onChange={(event) => setFilters((current) => ({ ...current, time_to: event.target.value }))} className="input mt-2 disabled:bg-[#f1f4f2]" />
        </label>
        <label className="text-sm font-semibold text-[#31443a]">Fare
          <select value={filters.price_type} onChange={(event) => setFilters((current) => ({ ...current, price_type: event.target.value as RideFilters["price_type"] }))} className="input mt-2">
            <option value="all">Free and paid</option>
            <option value="free">Free rides only</option>
            <option value="paid">Paid rides only</option>
          </select>
        </label>
        <label className="text-sm font-semibold text-[#31443a]">Max price per seat (₹)
          <input type="number" inputMode="numeric" min={0} max={5000} step={1} placeholder="Any price" value={filters.max_price} onChange={(event) => setFilters((current) => ({ ...current, max_price: event.target.value.replace(/[^0-9]/g, "").slice(0, 4) }))} className="input mt-2" />
        </label>
        <label className="text-sm font-semibold text-[#31443a]">Minimum free seats
          <select value={filters.min_seats} onChange={(event) => setFilters((current) => ({ ...current, min_seats: event.target.value }))} className="input mt-2">
            <option value="">Any number of seats</option>
            {[1, 2, 3, 4].map((count) => <option key={count} value={count}>{count}+ {count === 1 ? "seat" : "seats"}</option>)}
          </select>
        </label>
        <p className="text-xs leading-5 text-[#7a8b82] sm:col-span-2 lg:col-span-3">Time filters need a date. “Departure time” above finds rides within 30 minutes of that exact time.</p>
      </fieldset>}

      {user && (savedSearches.length > 0 || favouriteRoutes.length > 0) && <section className="mt-4 flex flex-col gap-2.5" aria-label="Saved searches and favourite routes">
        {favouriteRoutes.length > 0 && <div className="flex flex-wrap items-center gap-2">
          <span className="inline-flex items-center gap-1.5 text-xs font-bold uppercase tracking-[0.12em] text-[#70837a]"><Icon name="heart" className="h-3.5 w-3.5" />Favourite routes</span>
          {favouriteRoutes.map((route) => <span key={route.id} className="fav-chip">
            <button type="button" onClick={() => applyFavourite(route)} className="font-semibold hover:underline">{route.origin} → {route.destination}</button>
            <button type="button" aria-label={`Remove favourite route ${route.origin} to ${route.destination}`} onClick={() => void removeFavourite(route.id)} className="px-1 text-[#7a8b82] hover:text-rose-700">×</button>
          </span>)}
        </div>}
        {savedSearches.length > 0 && <div className="flex flex-wrap items-center gap-2">
          <span className="inline-flex items-center gap-1.5 text-xs font-bold uppercase tracking-[0.12em] text-[#70837a]"><Icon name="bookmark" className="h-3.5 w-3.5" />Saved searches</span>
          {savedSearches.map((saved) => <span key={saved.id} className="fav-chip">
            <button type="button" onClick={() => applySavedSearch(saved)} className="font-semibold hover:underline" aria-label={`Apply saved search ${savedSearchLabel(saved)}`}>{savedSearchLabel(saved)}</button>
            <button type="button" aria-label={`Delete saved search ${savedSearchLabel(saved)}`} onClick={() => void removeSavedSearch(saved.id)} className="px-1 text-[#7a8b82] hover:text-rose-700">×</button>
          </span>)}
        </div>}
      </section>}

      {!loading && rides.length > 0 && <div className="mt-6 flex flex-wrap items-center justify-between gap-3">
        <p className="text-sm font-semibold text-[#5d7067]" role="status">{visibleRides.length} of {rides.length} {rides.length === 1 ? "ride" : "rides"} shown{hasSearched ? " for your route" : ""}</p>
        <div className="flex flex-wrap items-center gap-2">
          <div className="segmented" role="group" aria-label="Results view">
            <button type="button" aria-pressed={view === "list"} onClick={() => setView("list")} className={`segmented-item ${view === "list" ? "segmented-item-active" : ""}`}>List</button>
            <button type="button" aria-pressed={view === "map"} onClick={() => setView("map")} className={`segmented-item inline-flex items-center gap-1.5 ${view === "map" ? "segmented-item-active" : ""}`}><Icon name="map" className="h-4 w-4" />Map</button>
          </div>
          <div className="segmented" role="group" aria-label="Filter by ride type">
            {([["all", "All"], ["car", "Car"], ["two_wheeler", "Two-wheeler"], ["free", "Free"]] as const).map(([value, label]) => (
              <button key={value} type="button" aria-pressed={vehicleFilter === value} onClick={() => setVehicleFilter(value)} className={`segmented-item ${vehicleFilter === value ? "segmented-item-active" : ""}`}>{label}</button>
            ))}
          </div>
          <label className="flex items-center gap-2 text-xs font-bold text-[#5d7067]">Sort
            <select value={sortBy} onChange={(event) => setSortBy(event.target.value as "time" | "price" | "seats")} aria-label="Sort rides" className="input !min-h-9 !w-auto !rounded-lg !py-1.5 text-xs font-semibold">
              <option value="time">Earliest departure</option>
              <option value="price">Lowest price</option>
              <option value="seats">Most seats</option>
            </select>
          </label>
        </div>
      </div>}

      <div className="mt-4">
        {loading && <div className="grid gap-4 md:grid-cols-2">
          {[1, 2, 3, 4].map((item) => <div key={item} className="card p-6" aria-hidden="true">
            <div className="skeleton h-5 w-2/3" />
            <div className="skeleton mt-3 h-4 w-1/3" />
            <div className="skeleton mt-6 h-4 w-1/2" />
            <div className="skeleton mt-4 h-10 w-40 rounded-xl" />
          </div>)}
          <p className="sr-only" role="status">Loading rides...</p>
        </div>}

        {!loading && visibleRides.length > 0 && view === "map" && <div>
          {selectedMapRide && <div className="card overflow-hidden p-3 sm:p-4">
            <RideMap
              rides={visibleRides.map((ride) => ({
                id: ride.id,
                origin: ride.origin,
                destination: ride.destination,
                label: `${ride.origin} → ${ride.destination} with ${ride.driver_name}`,
              }))}
              selectedId={selectedMapRide.id}
              onSelect={setSelectedRideId}
            />
          </div>}
          {selectedMapRide && <div className="mt-4" aria-live="polite">
            <RideCard ride={selectedMapRide} user={user} requested={requestedRideIds.includes(selectedMapRide.id)} busy={bookingRideId === selectedMapRide.id} onBook={book} />
          </div>}
        </div>}

        {!loading && visibleRides.length > 0 && view === "list" && <div className="grid gap-4 md:grid-cols-2">
          {visibleRides.map((ride) => <RideCard key={ride.id} ride={ride} user={user} requested={requestedRideIds.includes(ride.id)} busy={bookingRideId === ride.id} onBook={book} />)}
        </div>}

        {!loading && !visibleRides.length && <div className="empty-state">
          <span className="empty-state-icon"><Icon name="route" className="h-6 w-6" /></span>
          <p className="font-bold text-[#31443a]">{rides.length ? "No rides match these filters." : "No rides found for those places yet."}</p>
          <p className="mt-1 text-sm text-[#64766c]">{rides.length ? "Change the ride type or sort, or clear the filters to see all results." : "Try a nearby sector, a different departure time, or show all rides."}</p>
          <button onClick={clearFilters} className="btn btn-outline btn-sm mt-4">{filtersActive ? "Clear search and show all rides" : "Show all rides"}</button>
        </div>}
      </div>
    </main>
  );
}

function RideCard({ ride, user, requested, busy, onBook }: { ride: Ride; user: User | null; requested: boolean; busy?: boolean; onBook: (id: number) => void }) {
  return (
    <article className="card ride-card flex flex-col p-5 sm:p-6">
      <div className="flex items-start justify-between gap-4">
        <div className="min-w-0">
          <p className="text-lg font-extrabold leading-snug">{ride.origin} <span className="text-[#16845c]">→</span> {ride.destination}</p>
          <div className="mt-2 flex flex-wrap items-center gap-2">
            <span className="avatar h-8 w-8 text-xs" aria-hidden="true">{ride.driver_name.trim().charAt(0).toUpperCase()}</span>
            <span className="text-sm text-[#65766d]">With <strong className="font-bold text-[#31443a]">{ride.driver_name}</strong></span>
            <Stars value={ride.driver_rating} count={ride.driver_review_count} />
          </div>
        </div>
        <span className="badge badge-green shrink-0"><Icon name={ride.vehicle_type === "two_wheeler" ? "scooter" : "car"} className="h-4 w-4" />{ride.vehicle_type === "two_wheeler" ? "Two-wheeler" : ride.vehicle_type === "four_wheeler" ? "Car" : "Ride"}</span>
      </div>
      <div className="mt-5 flex flex-wrap items-center gap-x-5 gap-y-2 text-sm text-[#31443a]">
        <span className="inline-flex items-center gap-1.5 font-semibold"><Icon name="clock" className="h-4 w-4 text-[#16845c]" />{formatDeparture(ride.departure_time)}</span>
        <span className="inline-flex items-center gap-1.5 font-semibold"><Icon name="users" className="h-4 w-4 text-[#16845c]" />{ride.available_seats} {ride.available_seats === 1 ? "seat" : "seats"} left</span>
      </div>
      <p className="mt-3 inline-flex items-start gap-1.5 text-sm text-[#65766d]"><Icon name="pin" className="mt-0.5 h-4 w-4 shrink-0" />{ride.pickup_location}</p>
      <div className="mt-auto flex flex-wrap items-center justify-between gap-3 pt-5">
        <p className="rounded-full bg-[#e8f4eb] px-3 py-1.5 text-sm font-extrabold text-[#126b4b]">{priceLabel(ride)}</p>
        <button disabled={requested || busy} onClick={() => onBook(ride.id)} className={`btn ${requested ? "btn-soft" : "btn-primary"}`}>
          {requested ? <><Icon name="check" className="h-4 w-4" />Request sent</> : busy ? "Requesting..." : !user ? "Sign in to request" : !user.is_verified ? "Verify workplace first" : "Request booking"}
        </button>
      </div>
    </article>
  );
}

function OfferRide({ user, setMessage, navigate }: { user: User | null; setMessage: MessageHandler; navigate: (page: Page) => void }) {
  const [vehicle, setVehicle] = useState<Vehicle | null>(null);
  const [profileLoaded, setProfileLoaded] = useState(false);
  const [vehicleForm, setVehicleForm] = useState<VehicleDetails>(emptyVehicleDetails());
  const [origin, setOrigin] = useState("");
  const [destination, setDestination] = useState("");
  const [pickupLocation, setPickupLocation] = useState("");
  const [seats, setSeats] = useState(3);
  const [priceType, setPriceType] = useState<"free" | "paid">("free");
  const [pricePerSeat, setPricePerSeat] = useState("");
  const [recurrenceEnabled, setRecurrenceEnabled] = useState(false);
  const [recurrenceDays, setRecurrenceDays] = useState<string[]>(["Monday", "Tuesday", "Wednesday", "Thursday", "Friday"]);
  const [recurrenceEnd, setRecurrenceEnd] = useState("");
  const [savingVehicle, setSavingVehicle] = useState(false);
  const [uploadingLicense, setUploadingLicense] = useState(false);
  const [publishing, setPublishing] = useState(false);
  const [step, setStep] = useState(1);
  const [vehicleErrors, setVehicleErrors] = useState<Partial<Record<keyof VehicleDetails, string>>>({});
  const [licenseError, setLicenseError] = useState("");
  const [rideErrors, setRideErrors] = useState<Record<string, string>>({});
  const licenseFormRef = useRef<HTMLFormElement>(null);
  const publishFormRef = useRef<HTMLFormElement>(null);

  useEffect(() => {
    api("/profile").then((data) => {
      if (data.vehicle) {
        const saved = data.vehicle as Vehicle;
        setVehicle(saved);
        setVehicleForm({
          vehicle_type: saved.vehicle_type,
          make: saved.make || "",
          model: saved.model,
          color: saved.color || "",
          registration_number: saved.registration_number || "",
          license_number: "",
          license_expiry: saved.license_expiry || "",
          capacity: saved.capacity,
        });
        setSeats(Math.min(3, saved.capacity));
      }
    }).catch((error) => setMessage(error instanceof Error ? error.message : "Could not load your driver profile", "error"))
      .finally(() => setProfileLoaded(true));
  }, [setMessage]);

  async function saveVehicle(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const validation = validateVehicleDetails(vehicleForm, vehicle?.license_number_set);
    setVehicleErrors(validation);
    if (Object.keys(validation).length) return;
    setSavingVehicle(true);
    try {
      const saved = await api("/profile/vehicle", {
        method: "PUT",
        body: JSON.stringify({
          make: vehicleForm.make,
          model: vehicleForm.model,
          color: vehicleForm.color || null,
          registration_number: vehicleForm.registration_number,
          license_number: vehicleForm.license_number || null,
          license_expiry: vehicleForm.license_expiry || null,
          vehicle_type: vehicleForm.vehicle_type,
          capacity: vehicleForm.capacity,
        }),
      });
      setVehicle(saved);
      setVehicleForm((current) => ({ ...current, license_number: "" }));
      setSeats((current) => Math.min(current, saved.capacity));
      setMessage("Vehicle registered. Upload your driving licence for review.");
      setStep(2);
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "Could not register vehicle", "error");
    } finally {
      setSavingVehicle(false);
    }
  }

  async function uploadLicense(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const file = new FormData(event.currentTarget).get("file");
    if (!(file instanceof File) || !file.size) {
      setLicenseError("Choose your driving licence file (PDF, JPG, or PNG).");
      return;
    }
    setLicenseError("");
    setUploadingLicense(true);
    try {
      const result = await api("/profile/vehicle/license", { method: "POST", body: new FormData(event.currentTarget) });
      setVehicle((current) => current ? { ...current, license_status: result.status, license_file_name: result.file_name } : current);
      licenseFormRef.current?.reset();
      setMessage("Driving licence submitted for admin review.");
    } catch (error) {
      setLicenseError(error instanceof Error ? error.message : "Could not upload driving licence");
    } finally {
      setUploadingLicense(false);
    }
  }

  function toggleDay(day: string) {
    setRecurrenceDays((days) => days.includes(day) ? days.filter((item) => item !== day) : [...days, day]);
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const departureTime = String(form.get("departure_time") ?? "");
    const errors: Record<string, string> = {};
    if (origin.trim().length < 2) errors.origin = "Enter a pickup place (at least 2 characters).";
    if (destination.trim().length < 2) errors.destination = "Enter a destination place (at least 2 characters).";
    if (!errors.origin && !errors.destination && origin.trim().toLowerCase() === destination.trim().toLowerCase()) {
      errors.destination = "Choose a different destination from the pickup place.";
    }
    if (!departureTime) errors.departure_time = "Choose the departure date and time.";
    else if (new Date(departureTime).getTime() <= Date.now()) errors.departure_time = "Choose a departure time in the future.";
    const maxSeats = vehicle?.capacity || 7;
    if (!Number.isInteger(seats) || seats < 1 || seats > maxSeats) errors.seats = `Choose between 1 and ${maxSeats} seats.`;
    const price = Number(pricePerSeat);
    if (priceType === "paid" && (!Number.isInteger(price) || price < 1 || price > 5000)) {
      errors.price = "Enter a price per person between ₹1 and ₹5000, or choose a free ride.";
    }
    if (recurrenceEnabled && !recurrenceDays.length) errors.recurrenceDays = "Choose at least one weekday for your recurring ride.";
    if (recurrenceEnabled && !recurrenceEnd) errors.recurrenceEnd = "Choose an end date for your recurring ride.";
    else if (recurrenceEnabled && departureTime && recurrenceEnd < departureTime.slice(0, 10)) {
      errors.recurrenceEnd = "The end date cannot be before the departure date.";
    }
    setRideErrors(errors);
    if (Object.keys(errors).length) return;
    setPublishing(true);
    try {
      const created = await api("/rides", {
        method: "POST",
        body: JSON.stringify({
          origin,
          destination,
          departure_time: departureTime,
          seats,
          pickup_location: pickupLocation || null,
          recurrence_days: recurrenceEnabled ? recurrenceDays : [],
          recurrence_end: recurrenceEnabled ? recurrenceEnd : null,
          price_type: priceType,
          price_per_seat: priceType === "paid" ? price : null,
        }),
      });
      setMessage(Array.isArray(created) && created.length > 1 ? `${created.length} rides published for your recurring schedule.` : "Ride offer published. Commuters can now find it.");
      publishFormRef.current?.reset();
      setOrigin("");
      setDestination("");
      setPickupLocation("");
      setPriceType("free");
      setPricePerSeat("");
      setRecurrenceEnabled(false);
      setRecurrenceDays(["Monday", "Tuesday", "Wednesday", "Thursday", "Friday"]);
      setRecurrenceEnd("");
      setRideErrors({});
      setStep(1);
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "Could not publish ride", "error");
    } finally {
      setPublishing(false);
    }
  }

  const workplaceVerified = !!user?.is_verified;
  const licenseApproved = vehicle?.license_status === "approved";
  const canPublish = workplaceVerified && !!vehicle && licenseApproved;
  const requirements = [
    { label: "Workplace verified", met: workplaceVerified },
    { label: "Vehicle registered", met: !!vehicle },
    { label: "Driving licence approved", met: licenseApproved },
  ];

  return (
    <main className="page-shell max-w-4xl">
      <p className="eyebrow">For drivers</p>
      <h1 className="page-title">Offer a ride</h1>
      <p className="mt-2 max-w-2xl text-[#64766c]">Set up your vehicle, submit your licence, and publish rides once your workplace and licence are approved.</p>

      <section className="card mt-7 p-5 sm:p-6" aria-label="Publishing requirements">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h2 className="text-base font-extrabold">Before you publish</h2>
          {profileLoaded && !canPublish && <button type="button" onClick={() => navigate("profile")} className="btn btn-outline btn-sm">Open profile</button>}
        </div>
        <div className="mt-4 grid gap-2 sm:grid-cols-3">
          {requirements.map((requirement) => (
            <div key={requirement.label} className={`flex items-center gap-2 rounded-xl px-3 py-2.5 text-sm font-semibold ${requirement.met ? "bg-[#edf8f1] text-[#146c49]" : "bg-[#f5f7f5] text-[#6b7c73]"}`}>
              <span className={`grid h-6 w-6 shrink-0 place-items-center rounded-full ${requirement.met ? "bg-[#16845c] text-white" : "bg-[#e2e9e3] text-[#7a8b82]"}`}>
                {requirement.met ? <Icon name="check" className="h-3.5 w-3.5" /> : <span className="text-xs font-extrabold">–</span>}
              </span>
              {requirement.label}
            </div>
          ))}
        </div>
      </section>

      <ol className="mt-6 grid gap-2 sm:grid-cols-3" aria-label="Offer a ride steps">
        {[
          { number: 1, label: "Vehicle", done: !!vehicle },
          { number: 2, label: "Driving licence", done: licenseApproved },
          { number: 3, label: "Ride details", done: false },
        ].map((item) => (
          <li key={item.number}>
            <button type="button" onClick={() => { if (item.number === 1 || vehicle) setStep(item.number); }} disabled={item.number > 1 && !vehicle} aria-current={step === item.number ? "step" : undefined} className={`step-pill ${step === item.number ? "step-pill-active" : ""} ${item.done && step !== item.number ? "step-pill-done" : ""}`}>
              <span className={`grid h-7 w-7 shrink-0 place-items-center rounded-full text-xs font-extrabold ${step === item.number ? "bg-[#153f2f] text-white" : item.done ? "bg-[#16845c] text-white" : "bg-[#e2e9e3] text-[#5d7067]"}`}>{item.done && step !== item.number ? <Icon name="check" className="h-4 w-4" /> : item.number}</span>
              <span>{item.label}</span>
            </button>
          </li>
        ))}
      </ol>

      {step === 1 && <section className="card mt-4 p-5 sm:p-6">
        <div className="flex items-start gap-3">
          <span className="grid h-9 w-9 shrink-0 place-items-center rounded-xl bg-[#e8f4eb] text-sm font-extrabold text-[#126b4b]">1</span>
          <div>
            <h2 className="text-lg font-extrabold">Register your vehicle</h2>
            <p className="mt-1 text-sm text-[#65766c]">Choose your vehicle type, brand, and model. Add your registration number, licence number, and licence expiry. We store only a secure one-way hash of the licence number.</p>
          </div>
        </div>
        <form onSubmit={saveVehicle} className="mt-5 space-y-4">
          <VehicleFields
            idPrefix="offer-vehicle"
            value={vehicleForm}
            errors={vehicleErrors}
            onChange={(patch) => {
              setVehicleForm((current) => ({ ...current, ...patch }));
              setVehicleErrors((current) => {
                const next = { ...current };
                for (const key of Object.keys(patch) as (keyof VehicleDetails)[]) delete next[key];
                return next;
              });
              if (patch.capacity) setSeats((current) => Math.min(current, patch.capacity ?? current));
            }}
            licenseNumberSet={vehicle?.license_number_set}
          />
          <div className="flex flex-wrap items-center gap-3">
            <button disabled={savingVehicle} className="btn btn-primary">{savingVehicle ? "Saving..." : vehicle ? "Save vehicle changes" : "Save vehicle details"}</button>
            {vehicle && <button type="button" onClick={() => setStep(2)} className="btn btn-emerald">Continue to licence <Icon name="arrow" className="h-4 w-4" /></button>}
            <p className="text-xs text-slate-500">Brand, model, registration number, and licence expiry are required.</p>
          </div>
        </form>
      </section>}

      {step === 2 && <section className="card mt-4 p-5 sm:p-6">
        <div className="flex items-start gap-3">
          <span className="grid h-9 w-9 shrink-0 place-items-center rounded-xl bg-[#e8f4eb] text-sm font-extrabold text-[#126b4b]">2</span>
          <div className="min-w-0 flex-1">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <h2 className="text-lg font-extrabold">Upload driving licence</h2>
              {vehicle && <span className={badgeTone(vehicle.license_status)}>{pretty(vehicle.license_status)}</span>}
            </div>
            <p className="mt-1 text-sm text-[#65766c]">PDF, JPG, or PNG, up to 5 MB. Only administrators can view this document.</p>
          </div>
        </div>
        {!vehicle && <p className="mt-4 rounded-xl bg-[#f5f7f5] px-4 py-3 text-sm text-[#65766c]">Save your vehicle details before uploading a licence.</p>}
        {vehicle && licenseApproved && <p className="mt-4 flex items-center gap-2 rounded-xl bg-[#edf8f1] px-4 py-3 text-sm font-semibold text-[#146c49]"><Icon name="check" className="h-4 w-4" />Your driving licence is approved.</p>}
        {vehicle && !licenseApproved && <>
          <form ref={licenseFormRef} onSubmit={uploadLicense} noValidate className="mt-4 flex flex-col gap-3 sm:flex-row">
            <input name="file" type="file" accept=".pdf,.jpg,.jpeg,.png,application/pdf,image/jpeg,image/png" aria-label="Driving licence file" aria-invalid={!!licenseError} aria-describedby={licenseError ? "offer-license-error" : undefined} onChange={() => setLicenseError("")} className={`input flex-1 ${licenseError ? "input-error" : ""}`} />
            <button disabled={uploadingLicense} className="btn btn-emerald shrink-0">{uploadingLicense ? "Uploading..." : vehicle.license_status === "pending" ? "Replace licence" : "Submit for review"}</button>
          </form>
          <FieldError id="offer-license-error" message={licenseError} />
        </>}
        <div className="mt-5 flex flex-wrap items-center justify-between gap-3 border-t border-[#edf1ee] pt-4">
          <button type="button" onClick={() => setStep(1)} className="btn btn-outline btn-sm"><Icon name="arrowLeft" className="h-4 w-4" />Back to vehicle</button>
          <div className="flex flex-wrap items-center gap-3">
            {vehicle && !licenseApproved && <p className="text-xs font-semibold text-[#8a5a0b]">Your licence must be approved before you can publish.</p>}
            <button type="button" onClick={() => setStep(3)} className="btn btn-emerald btn-sm">Continue to ride details <Icon name="arrow" className="h-4 w-4" /></button>
          </div>
        </div>
      </section>}

      {step === 3 && <section className="card mt-4 p-5 sm:p-6">
        <div className="flex items-start gap-3">
          <span className="grid h-9 w-9 shrink-0 place-items-center rounded-xl bg-[#e8f4eb] text-sm font-extrabold text-[#126b4b]">3</span>
          <div>
            <h2 className="text-lg font-extrabold">Publish a ride</h2>
            <p className="mt-1 text-sm text-[#65766c]">Tell commuters where you are going and when. You can repeat the ride on chosen weekdays.</p>
          </div>
        </div>
        <form ref={publishFormRef} onSubmit={submit} noValidate className="mt-5 space-y-5">
          <div className="grid gap-5 md:grid-cols-2">
            <LocationInput name="origin" label="From" value={origin} error={rideErrors.origin} onChange={(value) => { setOrigin(value); setRideErrors((current) => ({ ...current, origin: "" })); }} required />
            <LocationInput name="destination" label="To" value={destination} error={rideErrors.destination} onChange={(value) => { setDestination(value); setRideErrors((current) => ({ ...current, destination: "" })); }} required />
          </div>
          <div className="grid gap-5 md:grid-cols-2">
            <div>
              <label htmlFor="offer-departure" className="text-sm font-semibold">Departure
                <input id="offer-departure" name="departure_time" type="datetime-local" min={localDateTimeMin()} aria-invalid={!!rideErrors.departure_time} aria-describedby={rideErrors.departure_time ? "offer-departure-error" : undefined} onChange={() => setRideErrors((current) => ({ ...current, departure_time: "" }))} className={`input mt-2 ${rideErrors.departure_time ? "input-error" : ""}`} />
              </label>
              <FieldError id="offer-departure-error" message={rideErrors.departure_time} />
            </div>
            <div>
              <label htmlFor="offer-seats" className="text-sm font-semibold">Available seats
                <input id="offer-seats" name="seats" type="number" inputMode="numeric" min={1} max={vehicle?.capacity || 7} value={seats} aria-invalid={!!rideErrors.seats} aria-describedby={rideErrors.seats ? "offer-seats-error" : undefined} onChange={(event) => { setSeats(Number(event.target.value)); setRideErrors((current) => ({ ...current, seats: "" })); }} className={`input mt-2 ${rideErrors.seats ? "input-error" : ""}`} />
              </label>
              <FieldError id="offer-seats-error" message={rideErrors.seats} />
            </div>
          </div>
          <fieldset className="rounded-xl border border-[#e2e9e3] bg-[#fbfcfa] p-4">
            <legend className="px-1 text-sm font-semibold">Ride fare per person</legend>
            <div className="flex flex-wrap gap-2">
              <button type="button" aria-pressed={priceType === "free"} onClick={() => setPriceType("free")} className="weekday-chip">Free ride</button>
              <button type="button" aria-pressed={priceType === "paid"} onClick={() => setPriceType("paid")} className="weekday-chip">Paid ride</button>
            </div>
            {priceType === "paid" && <><label className="mt-3 block max-w-xs text-sm font-semibold">Amount per person (₹)
              <input name="price_per_seat" type="number" inputMode="numeric" min={1} max={5000} step={1} value={pricePerSeat} aria-invalid={!!rideErrors.price} aria-describedby={rideErrors.price ? "offer-price-error" : undefined} onChange={(event) => { setPricePerSeat(event.target.value.replace(/[^0-9]/g, "").slice(0, 4)); setRideErrors((current) => ({ ...current, price: "" })); }} placeholder="e.g. 50" className={`input mt-2 bg-white ${rideErrors.price ? "input-error" : ""}`} />
            </label>
            <FieldError id="offer-price-error" message={rideErrors.price} /></>}
            <p className="mt-2 text-xs text-slate-500">{priceType === "paid" ? "Commuters pay you directly. Use the ride chat to agree on the final amount." : "You will not ask commuters for money. Use the ride chat to agree on pickup and drop points."}</p>
          </fieldset>
          <LocationInput name="pickup_location" label="Pickup location (optional)" value={pickupLocation} onChange={setPickupLocation} placeholder="e.g. Near Botanical Garden Metro" />
          <div className="rounded-xl border border-[#e2e9e3] bg-[#fbfcfa] p-4">
            <label className="flex items-center gap-3 text-sm font-semibold">
              <input name="recurrence" type="checkbox" value="weekday" checked={recurrenceEnabled} onChange={(event) => setRecurrenceEnabled(event.target.checked)} className="h-4 w-4 accent-[#16845c]" />
              Repeat on selected weekdays
            </label>
            {recurrenceEnabled && <div className="mt-4 space-y-4">
              <div>
                <p className="text-xs font-bold uppercase tracking-wider text-[#70837a]">Weekdays</p>
                <div className="mt-2 flex flex-wrap gap-2">
                  {weekDays.map((day) => <button key={day} type="button" aria-pressed={recurrenceDays.includes(day)} onClick={() => { toggleDay(day); setRideErrors((current) => ({ ...current, recurrenceDays: "" })); }} className="weekday-chip">{day.slice(0, 3)}</button>)}
                </div>
                <FieldError id="offer-recurrence-days-error" message={rideErrors.recurrenceDays} />
              </div>
              <div>
                <label htmlFor="offer-recurrence-end" className="block text-sm font-semibold">Recurrence end date
                  <input id="offer-recurrence-end" name="recurrence_end" type="date" min={todayLocal()} value={recurrenceEnd} aria-invalid={!!rideErrors.recurrenceEnd} aria-describedby={rideErrors.recurrenceEnd ? "offer-recurrence-end-error" : undefined} onChange={(event) => { setRecurrenceEnd(event.target.value); setRideErrors((current) => ({ ...current, recurrenceEnd: "" })); }} className={`input mt-2 bg-white ${rideErrors.recurrenceEnd ? "input-error" : ""}`} />
                </label>
                <FieldError id="offer-recurrence-end-error" message={rideErrors.recurrenceEnd} />
              </div>
            </div>}
          </div>
          {profileLoaded && !canPublish && <p className="rounded-xl border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-900">Complete the requirements above and ask an administrator to approve them. <button type="button" onClick={() => navigate("profile")} className="font-bold underline underline-offset-2">Go to profile</button></p>}
          <div className="flex flex-col-reverse gap-3 sm:flex-row sm:items-center">
            <button type="button" onClick={() => setStep(2)} className="btn btn-outline sm:w-auto"><Icon name="arrowLeft" className="h-4 w-4" />Back to licence</button>
            <button disabled={!canPublish || publishing} className="btn btn-primary flex-1 py-3">{publishing ? "Publishing..." : "Publish ride"}</button>
          </div>
        </form>
      </section>}
    </main>
  );
}

type DashboardData = {
  offered_rides: Ride[];
  bookings: { id: number; status: string; driver_phone?: string | null; ride: Ride; reviewed?: boolean }[];
  incoming_bookings: { id: number; status: string; passenger_id?: number; passenger_name: string; passenger_phone?: string | null; ride: Ride; reviewed?: boolean }[];
  reviewed_booking_ids?: number[];
};
type ChatMessage = { id: number; sender_id: number; body: string; created_at: string; mine: boolean };
type ChatThread = {
  booking_id: number;
  status: string;
  other_name: string;
  other_phone?: string | null;
  ride: { origin: string; destination: string; departure_time: string; price_type?: string | null; price_per_seat?: number | null };
  messages: ChatMessage[];
};
type NotificationItem = { id: number; kind: string; title: string; body: string; booking_id: number | null; is_read: boolean; created_at: string };

function timeAgo(value: string) {
  const seconds = Math.max(0, Math.floor((Date.now() - new Date(value).getTime()) / 1000));
  if (seconds < 60) return "Just now";
  const minutes = Math.floor(seconds / 60);
  if (minutes < 60) return `${minutes}m ago`;
  const hours = Math.floor(minutes / 60);
  if (hours < 24) return `${hours}h ago`;
  const days = Math.floor(hours / 24);
  if (days < 7) return `${days}d ago`;
  return new Date(value).toLocaleDateString("en-IN", { dateStyle: "medium" });
}

function NotificationBell({ navigate }: { navigate: (page: Page) => void }) {
  const [open, setOpen] = useState(false);
  const [data, setData] = useState<{ unread_count: number; total?: number; items: NotificationItem[] }>({ unread_count: 0, total: 0, items: [] });
  const [loadingMore, setLoadingMore] = useState(false);
  const load = useCallback(async () => {
    try {
      setData(await api("/notifications"));
    } catch {
      // Keep the last list when a refresh fails.
    }
  }, []);

  useEffect(() => {
    let active = true;
    api("/notifications")
      .then((result) => { if (active) setData(result); })
      .catch(() => {
        // Keep the empty list when the first refresh fails.
      });
    // Skip background refresh while the tab is hidden to save requests.
    const refresh = () => { if (document.visibilityState === "visible") void load(); };
    const timer = window.setInterval(refresh, 12000);
    document.addEventListener("visibilitychange", refresh);
    return () => { active = false; window.clearInterval(timer); document.removeEventListener("visibilitychange", refresh); };
  }, [load]);

  async function loadMore() {
    if (loadingMore) return;
    setLoadingMore(true);
    try {
      const page = await api(`/notifications?limit=30&offset=${data.items.length}`);
      setData((current) => {
        const seen = new Set(current.items.map((entry) => entry.id));
        return {
          unread_count: page.unread_count,
          total: page.total,
          items: [...current.items, ...(page.items as NotificationItem[]).filter((entry) => !seen.has(entry.id))],
        };
      });
    } catch {
      // Keep the current list when loading older items fails.
    } finally {
      setLoadingMore(false);
    }
  }

  async function markAll() {
    try {
      await api("/notifications/read-all", { method: "POST" });
      await load();
    } catch {
      // The next refresh will show the current state.
    }
  }

  async function openItem(item: NotificationItem) {
    if (!item.is_read) {
      try { await api(`/notifications/${item.id}/read`, { method: "POST" }); } catch { /* Keep going to My rides. */ }
    }
    setOpen(false);
    navigate("dashboard");
    await load();
  }

  const unread = data.unread_count;
  return (
    <div className="relative">
      <button type="button" aria-label={unread ? `Notifications, ${unread} unread` : "Notifications"} aria-expanded={open} onClick={() => { setOpen((value) => !value); void load(); }} className="header-icon relative">
        <Icon name="bell" className="h-5 w-5" />
        {unread > 0 && <span className="absolute -right-0.5 -top-0.5 grid h-5 min-w-5 place-items-center rounded-full bg-[#f6b94a] px-1 text-[10px] font-extrabold text-[#2a1a00]">{unread > 9 ? "9+" : unread}</span>}
      </button>
      {open && <>
        <div className="fixed inset-0 z-40" onClick={() => setOpen(false)} />
        <div className="fixed inset-x-3 top-[4.5rem] z-50 overflow-hidden rounded-2xl border border-[#e2e9e3] bg-white text-[#172b23] shadow-2xl sm:absolute sm:inset-x-auto sm:right-0 sm:top-full sm:mt-2 sm:w-[min(22rem,calc(100vw-1.5rem))]">
          <div className="flex items-center justify-between gap-2 border-b border-[#edf1ee] px-4 py-3">
            <p className="text-sm font-extrabold">Notifications</p>
            {unread > 0 && <button type="button" onClick={() => void markAll()} className="text-xs font-bold text-[#16845c] hover:underline">Mark all as read</button>}
          </div>
          <div className="max-h-96 overflow-y-auto">
            {data.items.map((item) => <button key={item.id} type="button" onClick={() => void openItem(item)} className={`flex w-full items-start gap-3 border-b border-[#f0f4f1] px-4 py-3 text-left transition last:border-0 hover:bg-[#f5faf7] ${item.is_read ? "" : "bg-[#f2faf5]"}`}>
              <span className={`mt-1.5 h-2 w-2 shrink-0 rounded-full ${item.is_read ? "bg-transparent" : "bg-[#16845c]"}`} />
              <span className="min-w-0 flex-1">
                <span className="flex items-baseline justify-between gap-2"><span className="text-sm font-bold text-[#1e332a]">{item.title}</span><span className="shrink-0 text-[10px] font-semibold text-[#819087]">{timeAgo(item.created_at)}</span></span>
                <span className="mt-0.5 block break-words text-xs leading-5 text-[#65766c]">{item.body}</span>
              </span>
            </button>)}
            {!data.items.length && <p className="px-4 py-8 text-center text-sm text-[#65766c]">You are all caught up. Booking updates and chat messages will show here.</p>}
            {data.items.length > 0 && data.items.length < (data.total ?? data.items.length) && <button type="button" disabled={loadingMore} onClick={() => void loadMore()} className="w-full border-t border-[#edf1ee] px-4 py-2.5 text-xs font-bold text-[#16845c] transition hover:bg-[#f5faf7] disabled:opacity-60">{loadingMore ? "Loading..." : "Load older notifications"}</button>}
          </div>
        </div>
      </>}
    </div>
  );
}

function ChatPanel({ bookingId, onClose, onSos }: { bookingId: number; onClose: () => void; onSos?: () => void }) {
  const [thread, setThread] = useState<ChatThread | null>(null);
  const [text, setText] = useState("");
  const [sending, setSending] = useState(false);
  const [error, setError] = useState("");
  const listRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    const closeOnEscape = (event: KeyboardEvent) => { if (event.key === "Escape") onClose(); };
    window.addEventListener("keydown", closeOnEscape);
    return () => window.removeEventListener("keydown", closeOnEscape);
  }, [onClose]);

  const lastMessageId = useRef(0);
  const load = useCallback(async (afterId = 0) => {
    try {
      const url = afterId > 0
        ? `/bookings/${bookingId}/messages?after_id=${afterId}`
        : `/bookings/${bookingId}/messages`;
      const next = await api(url);
      setThread((current) => {
        if (!afterId || !current) return next;
        const seen = new Set(current.messages.map((entry) => entry.id));
        const fresh = (next.messages as ChatMessage[]).filter((entry) => !seen.has(entry.id));
        return fresh.length ? { ...current, messages: [...current.messages, ...fresh], status: next.status } : current;
      });
      if (next.messages.length) lastMessageId.current = next.messages[next.messages.length - 1].id;
      setError("");
    } catch (errorObject) {
      setError(errorObject instanceof Error ? errorObject.message : "Could not load chat");
    }
  }, [bookingId]);

  useEffect(() => {
    let active = true;
    lastMessageId.current = 0;
    api(`/bookings/${bookingId}/messages`)
      .then((next) => {
        if (!active) return;
        setThread(next);
        setError("");
        if (next.messages.length) lastMessageId.current = next.messages[next.messages.length - 1].id;
      })
      .catch((errorObject: unknown) => {
        if (active) setError(errorObject instanceof Error ? errorObject.message : "Could not load chat");
      });
    // Poll only for newer messages, and only while the tab is visible.
    const refresh = () => {
      if (document.visibilityState === "visible") void load(lastMessageId.current);
    };
    const timer = window.setInterval(refresh, 5000);
    document.addEventListener("visibilitychange", refresh);
    return () => { active = false; window.clearInterval(timer); document.removeEventListener("visibilitychange", refresh); };
  }, [bookingId, load]);

  useEffect(() => {
    listRef.current?.scrollTo({ top: listRef.current.scrollHeight });
  }, [thread?.messages.length]);

  async function send(event: FormEvent) {
    event.preventDefault();
    const body = text.trim();
    if (!body) return;
    setSending(true);
    try {
      await api(`/bookings/${bookingId}/messages`, { method: "POST", body: JSON.stringify({ body }) });
      setText("");
      await load(lastMessageId.current);
    } catch (errorObject) {
      setError(errorObject instanceof Error ? errorObject.message : "Could not send message");
    } finally {
      setSending(false);
    }
  }

  const chatOpen = thread ? ["requested", "accepted"].includes(thread.status) : true;
  const quickReplies = ["Hi! I'm on my way.", "Where should we meet?", "Let's meet at the pickup point.", "Is the fare fixed?"];
  const statusTone = thread ? (thread.status === "accepted" ? "badge badge-green" : thread.status === "requested" ? "badge badge-amber" : "badge badge-red") : "badge badge-slate";
  return (
    <div className="fixed inset-0 z-[60] flex items-end justify-center bg-slate-950/55 backdrop-blur-sm sm:items-center sm:p-6" onMouseDown={(event) => { if (event.target === event.currentTarget) onClose(); }}>
      <div role="dialog" aria-modal="true" aria-label={`Chat with ${thread?.other_name || "the other rider"}`} className="flex h-[90dvh] w-full max-w-lg flex-col overflow-hidden rounded-t-3xl bg-white shadow-2xl sm:h-[min(42rem,calc(100dvh-3rem))] sm:rounded-3xl">
        <div className="chat-header relative px-5 pb-4 pt-5 text-white">
          <div className="flex items-start gap-3">
            <span className="grid h-11 w-11 shrink-0 place-items-center rounded-full border border-white/20 bg-white/10 text-base font-extrabold text-[#b3ebc3]">{(thread?.other_name || "C").trim().charAt(0).toUpperCase()}</span>
            <div className="min-w-0 flex-1">
              <div className="flex flex-wrap items-center gap-2">
                <p className="truncate text-base font-extrabold">{thread?.other_name || "Loading chat..."}</p>
                {thread && <span className={statusTone}>{pretty(thread.status)}</span>}
              </div>
              {thread && <p className="mt-1 text-xs text-[#d4e0d8]">{thread.ride.origin} → {thread.ride.destination}</p>}
              {thread && <p className="mt-1 flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-[#cfe0d5]"><span className="inline-flex items-center gap-1"><Icon name="clock" className="h-3.5 w-3.5" />{formatDeparture(thread.ride.departure_time)}</span><span className="font-bold text-[#a6e5bb]">{priceLabel(thread.ride)}</span></p>}
            </div>
            {onSos && <button type="button" aria-label="Open emergency safety options" onClick={onSos} className="inline-flex h-9 shrink-0 items-center gap-1.5 rounded-full border border-rose-300/50 bg-rose-500/25 px-3 text-xs font-bold text-rose-50 transition hover:bg-rose-500/40"><Icon name="siren" className="h-4 w-4" />SOS</button>}
            <button type="button" aria-label="Close chat" onClick={onClose} className="grid h-9 w-9 shrink-0 place-items-center rounded-full bg-white/10 text-white transition hover:bg-white/20"><Icon name="close" className="h-4 w-4" /></button>
          </div>
        </div>
        {thread && <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#e2e9e3] bg-[#f7faf8] px-4 py-2.5 text-xs text-[#65766c]">
          {thread.status === "accepted" ? (thread.other_phone ? <a href={`tel:${thread.other_phone}`} className="btn btn-emerald btn-sm"><Icon name="phone" className="h-4 w-4" />Call {thread.other_phone}</a> : <span>Booking accepted. No phone number is available for this account.</span>) : <span>Phone numbers are shared after the driver accepts the booking.</span>}
          <span>Agree on price, pickup, and drop in chat.</span>
        </div>}
        <div ref={listRef} className="flex-1 space-y-2 overflow-y-auto bg-[#f4f7f5] px-4 py-4" aria-live="polite">
          {!thread && !error && <p className="text-sm text-[#65766c]">Loading messages...</p>}
          {error && <p role="alert" className="rounded-lg bg-rose-50 px-3 py-2 text-xs font-semibold text-rose-700">{error}</p>}
          {thread && !thread.messages.length && <div className="mx-auto mt-6 max-w-xs rounded-2xl border border-dashed border-[#cddbd1] bg-white/70 px-4 py-5 text-center">
            <span className="mx-auto grid h-10 w-10 place-items-center rounded-full bg-[#e8f4eb] text-[#16845c]"><Icon name="message" className="h-5 w-5" /></span>
            <p className="mt-2 text-sm font-bold text-[#31443a]">Start the conversation</p>
            <p className="mt-1 text-xs leading-5 text-[#65766c]">Agree on the fare, pickup point, and drop point with {thread.other_name}.</p>
          </div>}
          {thread?.messages.map((message, index) => {
            const previous = thread.messages[index - 1];
            const sameSender = previous?.sender_id === message.sender_id;
            const newDay = !previous || dayKey(previous.created_at) !== dayKey(message.created_at);
            return <div key={message.id}>
              {newDay && <div className="my-3 flex items-center gap-2 text-[10px] font-bold uppercase tracking-wide text-[#7a8b82]"><span className="h-px flex-1 bg-[#dde6e0]" /><span>{formatChatDay(message.created_at)}</span><span className="h-px flex-1 bg-[#dde6e0]" /></div>}
              <div className={`flex ${message.mine ? "justify-end" : "justify-start"} ${sameSender && !newDay ? "mt-1" : "mt-2"}`}>
                <div className={`max-w-[82%] rounded-2xl px-3.5 py-2 text-sm shadow-sm ${message.mine ? "rounded-br-md bg-[#16845c] text-white" : "rounded-bl-md border border-[#e2e9e3] bg-white text-[#243a30]"}`}>
                  <p className="whitespace-pre-wrap break-words">{message.body}</p>
                  <p className={`mt-1 text-[10px] ${message.mine ? "text-white/70" : "text-[#7a8b82]"}`}>{new Date(message.created_at).toLocaleTimeString("en-IN", { hour: "numeric", minute: "2-digit" })}</p>
                </div>
              </div>
            </div>;
          })}
          {sending && <p className="mt-2 text-right text-[10px] font-semibold text-[#65766c]">Sending...</p>}
        </div>
        {chatOpen ? <>
          <div className="flex gap-2 overflow-x-auto border-t border-[#e2e9e3] bg-white px-4 pt-3">
            {quickReplies.map((reply) => <button key={reply} type="button" onClick={() => { setText(reply); inputRef.current?.focus(); }} className="shrink-0 rounded-full border border-[#d6e5db] bg-[#f7faf8] px-3 py-1.5 text-xs font-semibold text-[#31443a] transition hover:border-[#16845c] hover:text-[#126b4b]">{reply}</button>)}
          </div>
          <form onSubmit={send} className="flex items-end gap-2 bg-white px-4 pb-4 pt-3">
            <input ref={inputRef} value={text} onChange={(event) => setText(event.target.value)} maxLength={1000} required placeholder="Type a message..." aria-label={`Message to ${thread?.other_name || "the other rider"}`} className="input min-w-0 flex-1" />
            <button disabled={sending || !text.trim()} aria-label="Send message" className="btn btn-emerald h-12 w-12 shrink-0 rounded-full !p-0"><Icon name="send" className="h-5 w-5" /></button>
          </form>
        </> : <p className="border-t border-[#e2e9e3] bg-white px-4 py-4 text-xs font-semibold text-[#65766c]">This chat is closed because the booking was cancelled or rejected.</p>}
      </div>
    </div>
  );
}

function ReviewDialog({ bookingId, name, role, onClose, onReviewed }: { bookingId: number; name: string; role: "driver" | "passenger"; onClose: () => void; onReviewed: () => Promise<void> }) {
  const [rating, setRating] = useState(0);
  const [comment, setComment] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    const closeOnEscape = (event: KeyboardEvent) => { if (event.key === "Escape" && !busy) onClose(); };
    const previousOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    window.addEventListener("keydown", closeOnEscape);
    return () => { document.body.style.overflow = previousOverflow; window.removeEventListener("keydown", closeOnEscape); };
  }, [busy, onClose]);

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (!rating) { setError("Choose a rating from 1 to 5 stars."); return; }
    setBusy(true);
    setError("");
    try {
      await api(`/bookings/${bookingId}/review`, { method: "POST", body: JSON.stringify({ rating, comment: comment.trim() || null }) });
      await onReviewed();
    } catch (errorObject) {
      setError(errorObject instanceof Error ? errorObject.message : "Could not post your review. Please try again.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="fixed inset-0 z-[70] grid items-start justify-center overflow-y-auto bg-slate-950/60 px-4 py-4 backdrop-blur-sm sm:place-items-center sm:py-8" onMouseDown={(event) => { if (event.target === event.currentTarget && !busy) onClose(); }}>
      <form role="dialog" aria-modal="true" aria-labelledby="review-dialog-title" onSubmit={submit} className="my-auto w-full max-w-md rounded-3xl bg-white p-6 shadow-2xl sm:p-7">
        <div className="flex items-start justify-between gap-3">
          <div>
            <p className="text-xs font-bold uppercase tracking-[0.18em] text-emerald-700">Review</p>
            <h2 id="review-dialog-title" className="mt-1 text-xl font-extrabold">{role === "driver" ? `How was your ride with ${name}?` : `How was ${name} as a passenger?`}</h2>
          </div>
          <button type="button" aria-label="Close review dialog" onClick={onClose} disabled={busy} className="grid h-9 w-9 shrink-0 place-items-center rounded-full text-slate-500 hover:bg-slate-100 hover:text-slate-800"><Icon name="close" className="h-4 w-4" /></button>
        </div>
        <fieldset className="mt-5">
          <legend className="text-sm font-semibold text-[#31443a]">Your rating</legend>
          <div className="mt-2 flex items-center gap-1.5">
            {[1, 2, 3, 4, 5].map((value) => (
              <button key={value} type="button" aria-label={`${value} ${value === 1 ? "star" : "stars"}`} aria-pressed={rating >= value} onClick={() => setRating(value)} className={`grid h-11 w-11 place-items-center rounded-xl border transition ${rating >= value ? "border-[#f2b33d] bg-amber-50 text-[#c98a16]" : "border-[#e2e9e3] text-[#a8b5ad] hover:border-[#f2b33d]"}`}>
                <Icon name="star" className={`h-6 w-6 ${rating >= value ? "fill-[#f2b33d]" : ""}`} />
              </button>
            ))}
            <span className="ml-2 text-sm font-bold text-[#5d7067]" aria-live="polite">{rating ? `${rating}/5` : ""}</span>
          </div>
        </fieldset>
        <label className="mt-4 block text-sm font-semibold text-[#31443a]">Comment <span className="font-normal text-slate-500">(optional)</span>
          <textarea value={comment} onChange={(event) => setComment(event.target.value)} maxLength={500} rows={3} placeholder={role === "driver" ? "Was the ride safe and on time?" : "Was the passenger on time and respectful?"} className="input mt-2 resize-none" />
        </label>
        {error && <p role="alert" className="mt-3 rounded-xl border border-rose-200 bg-rose-50 px-3 py-2 text-sm text-rose-800">{error}</p>}
        <div className="mt-5 flex flex-col-reverse gap-2 sm:flex-row sm:justify-end">
          <button type="button" onClick={onClose} disabled={busy} className="btn btn-outline">Cancel</button>
          <button disabled={busy || !rating} className="btn btn-primary">{busy ? "Posting..." : "Post review"}</button>
        </div>
      </form>
    </div>
  );
}

function Dashboard({ setMessage, navigate }: { setMessage: MessageHandler; navigate: (page: Page) => void }) {
  const [data, setData] = useState<DashboardData | null>(null);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState<string | null>(null);
  const [chatBookingId, setChatBookingId] = useState<number | null>(null);
  const [sosBookingId, setSosBookingId] = useState<number | null>(null);
  const [reviewTarget, setReviewTarget] = useState<{ bookingId: number; name: string; role: "driver" | "passenger" } | null>(null);
  const [tab, setTab] = useState<"all" | "offered" | "bookings" | "incoming" | "history">("all");
  const [confirm, setConfirm] = useState<{ key: string; path: string; success: string; title: string; message: string } | null>(null);
  const [policy, setPolicy] = useState<CancellationPolicy | null>(null);

  const load = useCallback(async () => {
    try {
      setData(await api("/dashboard"));
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "Could not load dashboard", "error");
    } finally {
      setLoading(false);
    }
  }, [setMessage]);

  useEffect(() => {
    api("/dashboard")
      .then(setData)
      .catch((error: unknown) => setMessage(error instanceof Error ? error.message : "Could not load dashboard", "error"))
      .finally(() => setLoading(false));
  }, [setMessage]);

  useEffect(() => {
    let active = true;
    api("/cancellation-policy").then((result) => { if (active) setPolicy(result); }).catch(() => undefined);
    return () => { active = false; };
  }, []);

  async function action(key: string, path: string, success: string) {
    setBusy(key);
    try {
      await api(path, { method: "POST" });
      setMessage(success);
      setConfirm(null);
      await load();
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "Action failed", "error");
    } finally {
      setBusy(null);
    }
  }

  const [now] = useState(() => Date.now());
  const hasDeparted = (ride: Ride) => new Date(ride.departure_time).getTime() < now;
  const canReview = (status: string, ride: Ride, reviewed?: boolean) => status === "accepted" && !reviewed && hasDeparted(ride);
  const historyBookings = data ? data.bookings.filter((booking) =>
    ["cancelled", "rejected"].includes(booking.status) || (booking.status === "accepted" && hasDeparted(booking.ride))) : [];
  const historyOffered = data ? data.offered_rides.filter((ride) => ride.status === "cancelled" || hasDeparted(ride)) : [];
  const activeBookings = data ? data.bookings.filter((booking) => ["requested", "accepted"].includes(booking.status)).length : 0;
  const pendingIncoming = data ? data.incoming_bookings.filter((booking) => booking.status === "requested").length : 0;
  const upcomingOffered = data ? data.offered_rides.filter((ride) => ride.status === "scheduled" && !hasDeparted(ride)).length : 0;
  const dashboardTabs = data ? [
    { id: "all" as const, label: "All activity", count: data.offered_rides.length + data.bookings.length + data.incoming_bookings.length },
    { id: "offered" as const, label: "Offered rides", count: data.offered_rides.length },
    { id: "bookings" as const, label: "My bookings", count: data.bookings.length },
    { id: "incoming" as const, label: "Requests to review", count: data.incoming_bookings.length },
    { id: "history" as const, label: "History", count: historyBookings.length + historyOffered.length },
  ] : [];

  return (
    <main className="page-shell max-w-7xl">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <p className="eyebrow">Your activity</p>
          <h1 className="page-title">My rides</h1>
          <p className="mt-2 text-[#64766c]">Manage rides you offer, seats you requested, and incoming booking requests.</p>
        </div>
        <button type="button" onClick={() => { setLoading(true); void load(); }} disabled={loading} className="btn btn-outline btn-sm"><Icon name="refresh" className="h-4 w-4" />Refresh</button>
      </div>

      {data && <>
        <section className="mt-6 grid gap-3 sm:grid-cols-3" aria-label="Ride summary">
          <article className="stat-tile"><span className="stat-tile-icon"><Icon name="car" className="h-5 w-5" /></span><div><p className="text-2xl font-extrabold">{upcomingOffered}</p><p className="text-xs font-bold text-[#5d7067]">Upcoming offered rides</p></div></article>
          <article className="stat-tile"><span className="stat-tile-icon"><Icon name="route" className="h-5 w-5" /></span><div><p className="text-2xl font-extrabold">{activeBookings}</p><p className="text-xs font-bold text-[#5d7067]">Active seat requests</p></div></article>
          <article className={`stat-tile ${pendingIncoming ? "stat-tile-attention" : ""}`}><span className="stat-tile-icon"><Icon name="bell" className="h-5 w-5" /></span><div><p className="text-2xl font-extrabold">{pendingIncoming}</p><p className="text-xs font-bold text-[#5d7067]">Requests waiting for you</p></div></article>
        </section>
        <div className="segmented mt-5 w-full overflow-x-auto sm:w-auto" role="tablist" aria-label="My rides sections">
          {dashboardTabs.map((item) => (
            <button key={item.id} type="button" role="tab" aria-selected={tab === item.id} onClick={() => setTab(item.id)} className={`segmented-item ${tab === item.id ? "segmented-item-active" : ""}`}>{item.label} <span className="rounded-full bg-black/[0.06] px-1.5 text-[11px]">{item.count}</span></button>
          ))}
        </div>
      </>}

      {loading && !data && <div className="mt-8 grid gap-5 lg:grid-cols-2">
        {[1, 2, 3, 4].map((item) => <div key={item} className="card p-6" aria-hidden="true"><div className="skeleton h-5 w-1/2" /><div className="skeleton mt-3 h-4 w-2/3" /><div className="skeleton mt-5 h-9 w-32 rounded-xl" /></div>)}
        <p className="sr-only" role="status">Loading your rides...</p>
      </div>}

      {data && <div className="mt-5 grid gap-6 lg:grid-cols-2">
        {(tab === "all" || tab === "offered") && <section className="card p-5 sm:p-6">
          <div className="flex items-center justify-between gap-3">
            <h2 className="text-lg font-extrabold">Offered rides</h2>
            <span className="badge badge-slate">{data.offered_rides.length}</span>
          </div>
          <div className="mt-4 space-y-3">{data.offered_rides.map((ride) => <article key={ride.id} className="rounded-xl border border-[#e2e9e3] bg-[#fbfcfa] p-4">
            <div className="flex items-start justify-between gap-3">
              <p className="font-bold leading-snug">{ride.origin} <span className="text-[#16845c]">→</span> {ride.destination}</p>
              <span className={badgeTone(ride.status)}>{pretty(ride.status)}</span>
            </div>
            <p className="mt-2 inline-flex items-center gap-1.5 text-sm text-[#65766c]"><Icon name="clock" className="h-4 w-4" />{formatDeparture(ride.departure_time)}</p>
            <p className="mt-1 text-sm text-[#65766c]">{ride.available_seats} of {ride.total_seats ?? ride.available_seats} seats available</p>
            <p className="mt-1 text-sm font-semibold text-[#126b4b]">{priceLabel(ride)}</p>
            {ride.status === "scheduled" && <button disabled={busy === `ride-${ride.id}`} onClick={() => setConfirm({ key: `ride-${ride.id}`, path: `/rides/${ride.id}/cancel`, success: "Ride cancelled", title: "Cancel this ride?", message: "Accepted and pending bookings for this ride will also be cancelled. Commuters will get a notification." })} className="btn btn-danger btn-sm mt-3">{busy === `ride-${ride.id}` ? "Cancelling..." : "Cancel ride"}</button>}
          </article>)}
            {!data.offered_rides.length && <div className="empty-state">
              <span className="empty-state-icon"><Icon name="car" className="h-6 w-6" /></span>
              <p className="font-bold text-[#31443a]">You have not offered any rides yet.</p>
              <p className="mt-1 text-sm text-[#64766c]">Register your vehicle and publish a commute route to share seats.</p>
              <button onClick={() => navigate("offer")} className="btn btn-soft btn-sm mt-4">Offer a ride</button>
            </div>}
          </div>
        </section>}

        {(tab === "all" || tab === "bookings") && <section className="card p-5 sm:p-6">
          <div className="flex items-center justify-between gap-3">
            <h2 className="text-lg font-extrabold">My bookings</h2>
            <span className="badge badge-slate">{data.bookings.length}</span>
          </div>
          <div className="mt-4 space-y-3">{data.bookings.map((booking) => <article key={booking.id} className="rounded-xl border border-[#e2e9e3] bg-[#fbfcfa] p-4">
            <div className="flex items-start justify-between gap-3">
              <p className="font-bold leading-snug">{booking.ride.origin} <span className="text-[#16845c]">→</span> {booking.ride.destination}</p>
              <span className={badgeTone(booking.status)}>{pretty(booking.status)}</span>
            </div>
            <p className="mt-2 inline-flex items-center gap-1.5 text-sm text-[#65766c]"><Icon name="clock" className="h-4 w-4" />{formatDeparture(booking.ride.departure_time)}</p>
            <p className="mt-1 text-sm text-[#65766c]">With {booking.ride.driver_name} · <span className="font-semibold text-[#126b4b]">{priceLabel(booking.ride)}</span></p>
            {booking.status === "accepted" && booking.driver_phone && <a href={`tel:${booking.driver_phone}`} className="mt-2 inline-flex items-center gap-1.5 rounded-lg bg-[#e8f4eb] px-3 py-1.5 text-xs font-bold text-[#126b4b] transition hover:bg-[#dcefdf]"><Icon name="phone" className="h-3.5 w-3.5" />Call driver · {booking.driver_phone}</a>}
            {canReview(booking.status, booking.ride, booking.reviewed) && <button type="button" onClick={() => setReviewTarget({ bookingId: booking.id, name: booking.ride.driver_name, role: "driver" })} className="btn btn-outline btn-sm mt-2"><Icon name="star" className="h-4 w-4" />Rate your driver</button>}
            {booking.status === "accepted" && booking.reviewed && <p className="mt-2 inline-flex items-center gap-1.5 text-xs font-semibold text-[#16845c]"><Icon name="check" className="h-3.5 w-3.5" />You reviewed this ride</p>}
            {["requested", "accepted"].includes(booking.status) && <div className="mt-3 flex flex-wrap gap-2">
              <button type="button" onClick={() => setChatBookingId(chatBookingId === booking.id ? null : booking.id)} className={`btn btn-sm ${chatBookingId === booking.id ? "btn-outline" : "btn-soft"}`}><Icon name="mail" className="h-4 w-4" />{chatBookingId === booking.id ? "Close chat" : "Chat with driver"}</button>
              {booking.status === "accepted" && <button type="button" onClick={() => setSosBookingId(booking.id)} className="btn btn-sm border border-rose-200 bg-rose-50 text-rose-700 hover:bg-rose-100"><Icon name="siren" className="h-4 w-4" />SOS</button>}
              <button disabled={busy === `booking-${booking.id}`} onClick={() => setConfirm({ key: `booking-${booking.id}`, path: `/bookings/${booking.id}/cancel`, success: "Booking cancelled", title: "Cancel this booking?", message: "The driver will be notified. You can request another ride any time." })} className="btn btn-danger btn-sm">{busy === `booking-${booking.id}` ? "Cancelling..." : "Cancel booking"}</button>
            </div>}
            {chatBookingId === booking.id && <ChatPanel bookingId={booking.id} onClose={() => setChatBookingId(null)} onSos={() => setSosBookingId(booking.id)} />}
          </article>)}
            {!data.bookings.length && <div className="empty-state">
              <span className="empty-state-icon"><Icon name="route" className="h-6 w-6" /></span>
              <p className="font-bold text-[#31443a]">You have not requested a seat yet.</p>
              <p className="mt-1 text-sm text-[#64766c]">Search for a ride on your route and send a request.</p>
              <button onClick={() => navigate("find")} className="btn btn-soft btn-sm mt-4">Find a ride</button>
            </div>}
          </div>
        </section>}

        {(tab === "all" || tab === "incoming") && <section className="card p-5 sm:p-6 lg:col-span-2">
          <div className="flex items-center justify-between gap-3">
            <h2 className="text-lg font-extrabold">Incoming booking requests</h2>
            <span className="badge badge-slate">{data.incoming_bookings.length}</span>
          </div>
          <div className="mt-4 grid gap-3 md:grid-cols-2">{data.incoming_bookings.map((booking) => <article key={booking.id} className="rounded-xl border border-[#e2e9e3] bg-[#fbfcfa] p-4">
            <div className="flex items-start justify-between gap-3">
              <p className="font-bold">{booking.passenger_name}</p>
              <span className={badgeTone(booking.status)}>{pretty(booking.status)}</span>
            </div>
            <p className="mt-1 text-sm text-[#65766c]">{booking.ride.origin} → {booking.ride.destination}</p>
            <p className="mt-1 inline-flex items-center gap-1.5 text-sm text-[#65766c]"><Icon name="clock" className="h-4 w-4" />{formatDeparture(booking.ride.departure_time)}</p>
            <p className="mt-1 text-sm text-[#65766c]">Fare: <span className="font-semibold text-[#126b4b]">{priceLabel(booking.ride)}</span></p>
            {booking.status === "accepted" && booking.passenger_phone && <a href={`tel:${booking.passenger_phone}`} className="mt-2 inline-flex items-center gap-1.5 rounded-lg bg-[#e8f4eb] px-3 py-1.5 text-xs font-bold text-[#126b4b] transition hover:bg-[#dcefdf]"><Icon name="phone" className="h-3.5 w-3.5" />Call passenger · {booking.passenger_phone}</a>}
            {canReview(booking.status, booking.ride, booking.reviewed) && <button type="button" onClick={() => setReviewTarget({ bookingId: booking.id, name: booking.passenger_name, role: "passenger" })} className="btn btn-outline btn-sm mt-2"><Icon name="star" className="h-4 w-4" />Rate passenger</button>}
            {booking.status === "accepted" && booking.reviewed && <p className="mt-2 inline-flex items-center gap-1.5 text-xs font-semibold text-[#16845c]"><Icon name="check" className="h-3.5 w-3.5" />You reviewed this passenger</p>}
            {["requested", "accepted"].includes(booking.status) && <div className="mt-4 flex flex-wrap gap-2">
              {booking.status === "requested" && <>
                <button disabled={busy === `decide-${booking.id}`} onClick={() => setConfirm({ key: `decide-${booking.id}`, path: `/bookings/${booking.id}/decision?accepted=true`, success: "Booking accepted", title: "Accept this booking?", message: `Accept ${booking.passenger_name} for ${booking.ride.origin} → ${booking.ride.destination}? A seat will be reserved and both phone numbers will be shared.` })} className="btn btn-emerald btn-sm">Accept</button>
                <button disabled={busy === `decide-${booking.id}`} onClick={() => setConfirm({ key: `decide-${booking.id}`, path: `/bookings/${booking.id}/decision?accepted=false`, success: "Booking rejected", title: "Decline this request?", message: `${booking.passenger_name} will be notified that this seat is not available.` })} className="btn btn-outline btn-sm">Reject</button>
              </>}
              <button type="button" onClick={() => setChatBookingId(chatBookingId === booking.id ? null : booking.id)} className={`btn btn-sm ${chatBookingId === booking.id ? "btn-outline" : "btn-soft"}`}><Icon name="mail" className="h-4 w-4" />{chatBookingId === booking.id ? "Close chat" : "Chat with passenger"}</button>
              {booking.status === "accepted" && <button type="button" onClick={() => setSosBookingId(booking.id)} className="btn btn-sm border border-rose-200 bg-rose-50 text-rose-700 hover:bg-rose-100"><Icon name="siren" className="h-4 w-4" />SOS</button>}
            </div>}
            {chatBookingId === booking.id && <ChatPanel bookingId={booking.id} onClose={() => setChatBookingId(null)} onSos={() => setSosBookingId(booking.id)} />}
          </article>)}
            {!data.incoming_bookings.length && <p className="rounded-xl border border-dashed border-[#cddbd1] p-6 text-center text-sm text-[#64766c] md:col-span-2">New booking requests for your rides will show here.</p>}
          </div>
        </section>}

        {tab === "history" && <section className="card p-5 sm:p-6 lg:col-span-2">
          <div className="flex items-center justify-between gap-3">
            <h2 className="text-lg font-extrabold">Booking history</h2>
            <span className="badge badge-slate">{historyBookings.length + historyOffered.length}</span>
          </div>
          <p className="mt-1 text-sm text-[#65766c]">Past rides, cancelled rides, and requests that were declined or cancelled.</p>
          <div className="mt-4 grid gap-3 md:grid-cols-2">
            {historyBookings.map((booking) => <article key={`history-booking-${booking.id}`} className="rounded-xl border border-[#e2e9e3] bg-[#fbfcfa] p-4">
              <div className="flex items-start justify-between gap-3">
                <p className="font-bold leading-snug">{booking.ride.origin} → {booking.ride.destination}</p>
                <span className={badgeTone(booking.status)}>{pretty(booking.status)}</span>
              </div>
              <p className="mt-2 inline-flex items-center gap-1.5 text-sm text-[#65766c]"><Icon name="clock" className="h-4 w-4" />{formatDeparture(booking.ride.departure_time)}</p>
              <p className="mt-1 text-sm text-[#65766c]">Seat request with {booking.ride.driver_name} · <span className="font-semibold text-[#126b4b]">{priceLabel(booking.ride)}</span></p>
            </article>)}
            {historyOffered.map((ride) => <article key={`history-ride-${ride.id}`} className="rounded-xl border border-[#e2e9e3] bg-[#fbfcfa] p-4">
              <div className="flex items-start justify-between gap-3">
                <p className="font-bold leading-snug">{ride.origin} → {ride.destination}</p>
                <span className={badgeTone(ride.status)}>{ride.status === "scheduled" && hasDeparted(ride) ? "completed" : pretty(ride.status)}</span>
              </div>
              <p className="mt-2 inline-flex items-center gap-1.5 text-sm text-[#65766c]"><Icon name="clock" className="h-4 w-4" />{formatDeparture(ride.departure_time)}</p>
              <p className="mt-1 text-sm text-[#65766c]">Offered ride · <span className="font-semibold text-[#126b4b]">{priceLabel(ride)}</span></p>
            </article>)}
            {!historyBookings.length && !historyOffered.length && <p className="rounded-xl border border-dashed border-[#cddbd1] p-6 text-center text-sm text-[#64766c] md:col-span-2">Your completed rides, cancelled bookings, and declined requests will show here.</p>}
          </div>
        </section>}
      </div>}

      {policy && <section className="card mt-6 p-5 sm:p-6" aria-label="Cancellation policy">
        <div className="flex items-start gap-3">
          <span className="grid h-10 w-10 shrink-0 place-items-center rounded-xl bg-[#e8f4eb] text-[#16845c]"><Icon name="shield" className="h-5 w-5" /></span>
          <div>
            <h2 className="text-base font-extrabold">Cancellation policy</h2>
            <p className="mt-1 text-sm text-[#65766c]">{policy.summary}</p>
          </div>
        </div>
        <ul className="mt-3 list-disc space-y-1.5 pl-5 text-sm leading-6 text-[#5d7067]">{policy.rules.map((rule) => <li key={rule}>{rule}</li>)}</ul>
      </section>}

      {confirm && <ConfirmDialog title={confirm.title} message={confirm.message} confirmLabel={confirm.title.startsWith("Accept") ? "Accept booking" : confirm.title.startsWith("Decline") ? "Decline request" : "Yes, cancel"} busy={busy === confirm.key} onCancel={() => { if (!busy) setConfirm(null); }} onConfirm={() => void action(confirm.key, confirm.path, confirm.success)} />}
      {sosBookingId !== null && <SosDialog bookingId={sosBookingId} onClose={() => setSosBookingId(null)} onAlerted={() => setMessage("Safety alert sent. Your ride partner has been notified. Call 112 if you are in danger.", "info")} />}
      {reviewTarget && <ReviewDialog bookingId={reviewTarget.bookingId} name={reviewTarget.name} role={reviewTarget.role} onClose={() => setReviewTarget(null)} onReviewed={async () => { setReviewTarget(null); setMessage("Thanks! Your review was posted."); await load(); }} />}
    </main>
  );
}

function Profile({ user, setUser, setMessage, initialTab = "account" }: { user: User | null; setUser: (user: User) => void; setMessage: MessageHandler; initialTab?: ProfileTab }) {
  const [profile, setProfile] = useState<{
    profile: { preferred_time: string | null; phone: string | null; workplace_id: number | null; workplace_name: string | null; company: string | null } | null;
    vehicle: Vehicle | null;
    verification_status: string;
    rating?: { average: number | null; count: number };
  } | null>(null);
  const [workplaces, setWorkplaces] = useState<{ id: number; name: string }[]>([]);
  const [workplaceName, setWorkplaceName] = useState("");
  const [company, setCompany] = useState("");
  const [vehicleForm, setVehicleForm] = useState<VehicleDetails>(emptyVehicleDetails());
  const [driverFormOpen, setDriverFormOpen] = useState(false);
  const [vehicleSaving, setVehicleSaving] = useState(false);
  const [licenseUploading, setLicenseUploading] = useState(false);
  const [profileSaving, setProfileSaving] = useState(false);
  const [photoUploading, setPhotoUploading] = useState(false);
  const [preferredTime, setPreferredTime] = useState("");
  const [emailChallenge, setEmailChallenge] = useState<{ challenge_id: number; dev_code?: string } | null>(null);
  const [workEmail, setWorkEmail] = useState("");
  const [workplaceChallenge, setWorkplaceChallenge] = useState<{ challenge_id: number; dev_code?: string } | null>(null);
  const [workplaceCode, setWorkplaceCode] = useState("");
  const [workplaceSending, setWorkplaceSending] = useState(false);
  const [workplaceVerifying, setWorkplaceVerifying] = useState(false);
  const [workplaceCodeError, setWorkplaceCodeError] = useState("");
  const [workEmailError, setWorkEmailError] = useState("");
  const [profileErrors, setProfileErrors] = useState<{ company?: string }>({});
  const [photoError, setPhotoError] = useState("");
  const [licenseError, setLicenseError] = useState("");
  const [vehicleErrors, setVehicleErrors] = useState<Partial<Record<keyof VehicleDetails, string>>>({});
  const [emailOtpSending, setEmailOtpSending] = useState(false);
  const [emailOtpVerifying, setEmailOtpVerifying] = useState(false);
  const [emailOtpError, setEmailOtpError] = useState("");
  const [tab, setTab] = useState<ProfileTab>(initialTab);
  const [confirmRemovePhoto, setConfirmRemovePhoto] = useState(false);
  const licenseFormRef = useRef<HTMLFormElement>(null);
  const photoFormRef = useRef<HTMLFormElement>(null);

  useEffect(() => {
    api("/profile").then((data) => {
      setProfile(data);
      setWorkplaceName(data.profile?.workplace_name || "");
      setCompany(data.profile?.company || "");
      const savedTime = data.profile?.preferred_time || "";
      setPreferredTime(/^\d{2}:\d{2}/.test(savedTime) ? savedTime.slice(0, 5) : "");
      if (data.vehicle) {
        const saved = data.vehicle as Vehicle;
        setVehicleForm({
          vehicle_type: saved.vehicle_type,
          make: saved.make || "",
          model: saved.model,
          color: saved.color || "",
          registration_number: saved.registration_number || "",
          license_number: "",
          license_expiry: saved.license_expiry || "",
          capacity: saved.capacity,
        });
      }
    }).catch((error) => setMessage(error instanceof Error ? error.message : "Could not load your profile", "error"));
    api("/workplaces").then(setWorkplaces).catch((error) => setMessage(error instanceof Error ? error.message : "Could not load workplaces", "error"));
  }, [setMessage]);

  useEffect(() => {
    setTab(initialTab);
  }, [initialTab]);

  function resetDriverForm() {
    setVehicleErrors({});
    if (profile?.vehicle) {
      const saved = profile.vehicle;
      setVehicleForm({
        vehicle_type: saved.vehicle_type,
        make: saved.make || "",
        model: saved.model,
        color: saved.color || "",
        registration_number: saved.registration_number || "",
        license_number: "",
        license_expiry: saved.license_expiry || "",
        capacity: saved.capacity,
      });
    }
    setDriverFormOpen(false);
  }

  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const nextCompany = company.trim();
    if (nextCompany.length < 2) {
      setProfileErrors({ company: "Enter your company name (at least 2 characters)." });
      return;
    }
    setProfileErrors({});
    setProfileSaving(true);
    const trimmedWorkplace = workplaceName.trim();
    const matchedWorkplace = workplaces.find((item) => item.name.toLowerCase() === trimmedWorkplace.toLowerCase());
    const selectedWorkplace = matchedWorkplace ? matchedWorkplace.id : null;
    const previousCompany = profile?.profile?.company || "";
    try {
      const companyChanged = !!nextCompany && nextCompany.toLowerCase() !== previousCompany.toLowerCase() && !!user?.is_verified;
      await api("/profile", { method: "PUT", body: JSON.stringify({ workplace_id: selectedWorkplace, workplace_name: trimmedWorkplace || null, preferred_time: preferredTime || null, company: nextCompany || null }) });
      setProfile((current) => current ? { ...current, verification_status: companyChanged ? "not_submitted" : current.verification_status, profile: { ...current.profile, workplace_id: selectedWorkplace, workplace_name: trimmedWorkplace || null, preferred_time: preferredTime || null, company: nextCompany || null, phone: current.profile?.phone || null } } : current);
      if (companyChanged && user) {
        setUser({ ...user, is_verified: false });
        setMessage("Company updated. Verify your new work email to keep driver access.", "info");
      } else {
        setMessage("Profile updated.");
      }
    } catch (error) { setMessage(error instanceof Error ? error.message : "Could not update profile", "error"); }
    finally { setProfileSaving(false); }
  }

  async function uploadPhoto(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const file = new FormData(event.currentTarget).get("file");
    if (!(file instanceof File) || !file.size) {
      setPhotoError("Choose a JPG, PNG, or WebP photo up to 2 MB.");
      return;
    }
    setPhotoError("");
    setPhotoUploading(true);
    try {
      const result = await api("/profile/photo", { method: "POST", body: new FormData(event.currentTarget) });
      setUser(result.user);
      photoFormRef.current?.reset();
      setMessage("Profile photo updated.");
    } catch (error) { setPhotoError(error instanceof Error ? error.message : "Could not upload profile photo"); }
    finally { setPhotoUploading(false); }
  }

  async function removePhoto() {
    setPhotoUploading(true);
    setPhotoError("");
    try {
      const result = await api("/profile/photo", { method: "DELETE" });
      setUser(result.user);
      setConfirmRemovePhoto(false);
      setMessage("Profile photo removed.");
    } catch (error) { setMessage(error instanceof Error ? error.message : "Could not remove profile photo", "error"); }
    finally { setPhotoUploading(false); }
  }

  async function sendWorkEmailCode() {
    if (!company.trim() || company.trim().toLowerCase() !== (profile?.profile?.company || "").toLowerCase()) {
      setWorkEmailError("Select your company in Commuter details and save it first.");
      return;
    }
    const email = workEmail.trim().toLowerCase();
    if (!email || !EMAIL_PATTERN.test(email)) {
      setWorkEmailError("Enter a valid work email address, for example name@company.com.");
      return;
    }
    setWorkEmailError("");
    setWorkplaceSending(true);
    try {
      const result = await api("/verification/email-otp", { method: "POST", body: JSON.stringify({ work_email: email }) });
      setWorkplaceChallenge(result);
      setWorkplaceCode("");
      setWorkplaceCodeError("");
      setMessage("Verification code sent to your work email.", "info");
    } catch (error) { setWorkEmailError(error instanceof Error ? error.message : "Could not send work email code"); }
    finally { setWorkplaceSending(false); }
  }

  async function verifyWorkEmail() {
    if (!workplaceChallenge) return;
    if (workplaceCode.length !== 6) {
      setWorkplaceCodeError("Enter the 6-digit code sent to your work email.");
      return;
    }
    setWorkplaceCodeError("");
    setWorkplaceVerifying(true);
    try {
      const result = await api("/verification/email-verify", { method: "POST", body: JSON.stringify({ challenge_id: workplaceChallenge.challenge_id, code: workplaceCode }) });
      if (result.user) setUser(result.user);
      setProfile((current) => current ? { ...current, verification_status: result.status } : current);
      setWorkplaceChallenge(null);
      setWorkplaceCode("");
      setMessage(result.status === "approved" ? "Work email verified. Your workplace is verified." : "Work email confirmed. An administrator will review your company and verify your account.", result.status === "approved" ? "success" : "info");
    } catch (error) { setWorkplaceCodeError(error instanceof Error ? error.message : "Could not verify work email"); }
    finally { setWorkplaceVerifying(false); }
  }

  async function vehicle(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const validation = validateVehicleDetails(vehicleForm, profile?.vehicle?.license_number_set);
    setVehicleErrors(validation);
    if (Object.keys(validation).length) return;
    setVehicleSaving(true);
    try {
      const saved = await api("/profile/vehicle", { method: "PUT", body: JSON.stringify({
        make: vehicleForm.make,
        model: vehicleForm.model,
        color: vehicleForm.color || null,
        registration_number: vehicleForm.registration_number,
        license_number: vehicleForm.license_number || null,
        license_expiry: vehicleForm.license_expiry || null,
        vehicle_type: vehicleForm.vehicle_type,
        capacity: vehicleForm.capacity,
      }) });
      setProfile((current) => ({
        profile: current?.profile || null,
        verification_status: current?.verification_status || "not_submitted",
        vehicle: { ...saved },
      }));
      setVehicleForm((current) => ({ ...current, license_number: "", make: saved.make || current.make, model: saved.model, color: saved.color || "", license_expiry: saved.license_expiry || current.license_expiry }));
      setDriverFormOpen(false);
      if (user && user.role === "commuter") setUser({ ...user, role: "driver" });
      setMessage("Vehicle details saved. Upload your driving licence to complete registration.");
    } catch (error) { setMessage(error instanceof Error ? error.message : "Could not save vehicle", "error"); }
    finally { setVehicleSaving(false); }
  }

  async function licenseUpload(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const file = new FormData(event.currentTarget).get("file");
    if (!(file instanceof File) || !file.size) {
      setLicenseError("Choose your driving licence file (PDF, JPG, or PNG).");
      return;
    }
    setLicenseError("");
    setLicenseUploading(true);
    try {
      const result = await api("/profile/vehicle/license", { method: "POST", body: new FormData(event.currentTarget) });
      setProfile((current) => current?.vehicle ? { ...current, vehicle: { ...current.vehicle, license_status: result.status, license_file_name: result.file_name } } : current);
      licenseFormRef.current?.reset();
      setMessage("Driving licence submitted for review.");
    } catch (error) { setLicenseError(error instanceof Error ? error.message : "Could not upload driving licence"); }
    finally { setLicenseUploading(false); }
  }

  async function requestEmailOtp() {
    if (emailOtpSending) return;
    setEmailOtpError("");
    setEmailOtpSending(true);
    try {
      setEmailChallenge(await api("/auth/email-otp", { method: "POST" }));
      setMessage("Email verification code sent.", "info");
    } catch (error) { setEmailOtpError(error instanceof Error ? error.message : "Could not send email code"); }
    finally { setEmailOtpSending(false); }
  }

  async function verifyEmailOtp(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!emailChallenge || emailOtpVerifying) return;
    const form = new FormData(event.currentTarget);
    const code = String(form.get("code") ?? "");
    if (!/^\d{6}$/.test(code)) {
      setEmailOtpError("Enter the 6-digit code sent to your email.");
      return;
    }
    setEmailOtpError("");
    setEmailOtpVerifying(true);
    try {
      await api("/auth/verify-email", {
        method: "POST",
        body: JSON.stringify({ challenge_id: emailChallenge.challenge_id, code }),
      });
      if (user) setUser({ ...user, email_verified: true });
      setEmailChallenge(null);
      setMessage("Email verified.");
    } catch (error) { setEmailOtpError(error instanceof Error ? error.message : "Email verification failed"); }
    finally { setEmailOtpVerifying(false); }
  }

  const verificationStatus = user?.is_verified ? "approved" : profile?.verification_status || "not_submitted";
  const verificationPending = profile?.verification_status === "pending";
  const selectedCompany = companies.find((item) => item.name.toLowerCase() === company.trim().toLowerCase());
  const companyHint = selectedCompany
    ? `Use your work email at ${selectedCompany.name} (for example name@${selectedCompany.domains[0]}).`
    : company.trim()
      ? "We do not have a domain list for this company yet. Use your work email (not a personal email). An administrator will review it."
      : "Add your company in Commuter details, save it, then verify your work email.";
  const licenceApproved = profile?.vehicle?.license_status === "approved";
  const driverRequirements = [
    { label: "Work email verified", met: !!user?.is_verified },
    { label: "Vehicle registered", met: !!profile?.vehicle },
    { label: "Licence approved", met: licenceApproved },
  ];

  return (
    <main className="page-shell max-w-6xl">
      <p className="eyebrow">Your account</p>
      <h1 className="page-title">Profile</h1>
      {user && <div className="mt-5 flex flex-wrap items-center gap-4">
        {user.photo_url ? <img src={user.photo_url} alt={`${user.name} profile photo`} className="h-20 w-20 shrink-0 rounded-2xl border border-[#d6e5db] object-cover shadow-sm" /> : <span className="grid h-20 w-20 shrink-0 place-items-center rounded-2xl bg-[#e3f2e8] text-2xl font-extrabold text-[#126b4b]">{user.name.trim().charAt(0).toUpperCase()}</span>}
        <div className="min-w-0">
          <p className="text-xl font-extrabold text-[#20362b]">{user.name}</p>
          <div className="mt-2 flex flex-wrap items-center gap-x-4 gap-y-2 text-sm text-[#5d7067]">
            {user.phone && <span className="inline-flex items-center gap-1.5"><Icon name="users" className="h-4 w-4" />{user.phone}</span>}
            {user.email && <span className="inline-flex items-center gap-1.5"><Icon name="mail" className="h-4 w-4" />{user.email}</span>}
            {company && <span className="inline-flex items-center gap-1.5"><Icon name="building" className="h-4 w-4" />{company}</span>}
          </div>
          <div className="mt-2 flex flex-wrap gap-2">
            <span className="badge badge-slate">{pretty(user.role)}</span>
            <span className={badgeTone(verificationStatus)}>{verificationStatus === "approved" ? "Workplace verified" : `Verification ${pretty(verificationStatus)}`}</span>
            {profile?.rating && profile.rating.count > 0 && <span className="badge inline-flex items-center gap-1 border-[#f1d9a8] bg-amber-50 text-[#8a5a0b]"><Icon name="star" className="h-3.5 w-3.5 fill-[#f2b33d] text-[#e2a43a]" />{profile.rating.average?.toFixed(1)} · {profile.rating.count} {profile.rating.count === 1 ? "review" : "reviews"}</span>}
          </div>
        </div>
      </div>}

      <div className="segmented mt-6 w-full overflow-x-auto sm:w-auto" role="tablist" aria-label="Profile sections">
        {([["account", "Account"], ["workplace", "Workplace verification"], ["driver", profile?.vehicle ? "Driver & vehicle" : "Become a driver"]] as const).map(([id, label]) => (
          <button key={id} type="button" role="tab" aria-selected={tab === id} onClick={() => setTab(id)} className={`segmented-item ${tab === id ? "segmented-item-active" : ""}`}>{label}</button>
        ))}
      </div>

      <div className="mt-5 grid gap-6 md:grid-cols-2">
        {tab === "account" && <>
        <section className="card self-start p-5 sm:p-6">
          <h2 className="text-lg font-extrabold">Profile photo</h2>
          <p className="mt-1 text-sm text-[#65766c]">Add a clear photo of your face. It shows in the header and on your profile when you sign in.</p>
          <div className="mt-4 flex flex-wrap items-center gap-4">
            {user?.photo_url ? <img src={user.photo_url} alt="Your profile photo" className="h-16 w-16 shrink-0 rounded-2xl border border-[#d6e5db] object-cover" /> : <span className="grid h-16 w-16 shrink-0 place-items-center rounded-2xl bg-[#e8f4eb] text-[#16845c]"><Icon name="camera" className="h-6 w-6" /></span>}
            <form ref={photoFormRef} onSubmit={uploadPhoto} noValidate className="flex min-w-0 flex-1 flex-col gap-2 sm:flex-row">
              <input name="file" type="file" accept="image/jpeg,image/png,image/webp" aria-label="Profile photo file" aria-invalid={!!photoError} aria-describedby={photoError ? "photo-error" : undefined} onChange={() => setPhotoError("")} className={`input min-w-0 flex-1 ${photoError ? "input-error" : ""}`} />
              <button disabled={photoUploading} className="btn btn-emerald btn-sm shrink-0">{photoUploading ? "Uploading..." : user?.photo_url ? "Change photo" : "Upload photo"}</button>
            </form>
            {user?.photo_url && <button type="button" onClick={() => setConfirmRemovePhoto(true)} disabled={photoUploading} className="btn btn-outline btn-sm shrink-0">Remove</button>}
          </div>
          <FieldError id="photo-error" message={photoError} />
          <p className="mt-2 text-xs text-slate-500">JPG, PNG, or WebP, up to 2 MB.</p>
        </section>

        <form onSubmit={save} noValidate className="card p-5 sm:p-6">
          <h2 className="text-lg font-extrabold">Commuter details</h2>
          <p className="mt-1 text-sm text-[#65766c]">Choose your company, usual workplace, and preferred travel time.</p>
          <label className="mt-5 block text-sm font-semibold">Company
            <input name="company" maxLength={160} list="profile-companies" autoComplete="organization" aria-invalid={!!profileErrors.company} aria-describedby={profileErrors.company ? "profile-company-error" : undefined} value={company} onChange={(event) => { setCompany(event.target.value); if (profileErrors.company) setProfileErrors({}); }} placeholder="Select your company or type its name" className={`input mt-2 ${profileErrors.company ? "input-error" : ""}`} />
            <datalist id="profile-companies">{companies.map((item) => <option key={item.name} value={item.name} />)}</datalist>
            <span className="mt-1 block text-xs font-normal text-slate-500">Choose from the list or type your company. For listed companies, we check your work email domain. Other companies go to an administrator for review.</span>
          </label>
          <FieldError id="profile-company-error" message={profileErrors.company} />
          <label className="mt-4 block text-sm font-semibold">Workplace
            <input name="workplace" maxLength={160} list="profile-workplaces" value={workplaceName} onChange={(event) => setWorkplaceName(event.target.value)} placeholder="Select a workplace or type its name" className="input mt-2" />
            <datalist id="profile-workplaces">{workplaces.map((workplace) => <option key={workplace.id} value={workplace.name} />)}</datalist>
            <span className="mt-1 block text-xs font-normal text-slate-500">Choose from the list or type your office or landmark.</span>
          </label>
          <label className="mt-4 block text-sm font-semibold">Preferred time
            <input name="preferred_time" type="time" value={preferredTime} onChange={(event) => setPreferredTime(event.target.value)} className="input mt-2" />
            <span className="mt-1 block text-xs font-normal text-slate-500">Optional, for example 09:00 for a morning commute.</span>
          </label>
          <button disabled={profileSaving} className="btn btn-primary mt-5">{profileSaving ? "Saving..." : "Save profile"}</button>
        </form>
        </>}

        {tab === "workplace" && <>
        <section className="card p-5 sm:p-6">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <h2 className="text-lg font-extrabold">Workplace verification</h2>
            <span className={badgeTone(verificationStatus)}>{verificationStatus === "not_submitted" ? "Not submitted" : pretty(verificationStatus)}</span>
          </div>
          <p className="mt-1 text-sm text-[#65766c]">Verify your work email with a one-time code. Drivers must complete this step before they can publish rides.</p>
          {verificationStatus === "approved" ? <p className="mt-5 flex items-center gap-2 rounded-xl bg-[#edf8f1] px-4 py-3 text-sm font-semibold text-[#146c49]"><Icon name="check" className="h-4 w-4" />Your workplace is verified. You can book and offer rides.</p> : verificationPending ? <p className="mt-5 rounded-xl bg-amber-50 px-4 py-3 text-sm font-semibold text-amber-900">Your verification request is pending review.</p> : <>
            <label className="mt-5 block text-sm font-semibold">Work email address
              <input name="work_email" type="email" inputMode="email" autoComplete="email" aria-invalid={!!workEmailError} aria-describedby={workEmailError ? "work-email-error" : undefined} value={workEmail} onChange={(event) => { setWorkEmail(event.target.value); setWorkEmailError(""); setWorkplaceCodeError(""); setWorkplaceChallenge(null); setWorkplaceCode(""); }} placeholder={selectedCompany ? `name@${selectedCompany.domains[0]}` : "name@company.com"} className={`input mt-2 ${workEmailError ? "input-error" : ""}`} />
            </label>
            <FieldError id="work-email-error" message={workEmailError} />
            <p className="mt-1.5 text-xs text-[#6b7c73]">{companyHint}</p>
            {!workplaceChallenge ? <button type="button" onClick={sendWorkEmailCode} disabled={workplaceSending} className="btn btn-emerald mt-4">{workplaceSending ? "Sending code..." : "Send code to work email"}</button> : <>
              <p className="mt-4 text-sm text-slate-600">Enter the 6-digit code sent to {workEmail}. It expires in 5 minutes.</p>
              {workplaceChallenge.dev_code && <p className="mt-2 rounded-lg bg-amber-50 px-3 py-2 text-sm text-amber-900">Local development code: <strong>{workplaceChallenge.dev_code}</strong></p>}
              <div className="mt-3 flex flex-col gap-2 sm:flex-row">
                <input inputMode="numeric" autoComplete="one-time-code" maxLength={6} value={workplaceCode} aria-label="Work email verification code" aria-invalid={!!workplaceCodeError} aria-describedby={workplaceCodeError ? "workplace-code-error" : undefined} onChange={(event) => { setWorkplaceCode(event.target.value.replace(/\D/g, "").slice(0, 6)); setWorkplaceCodeError(""); }} placeholder="6-digit code" className={`input min-w-0 text-center tracking-[0.3em] ${workplaceCodeError ? "input-error" : ""}`} />
                <button type="button" onClick={verifyWorkEmail} disabled={workplaceVerifying} className="btn btn-emerald btn-sm shrink-0">{workplaceVerifying ? "Verifying..." : "Verify work email"}</button>
              </div>
              <FieldError id="workplace-code-error" message={workplaceCodeError} />
              <button type="button" onClick={sendWorkEmailCode} disabled={workplaceSending} className="mt-3 min-h-10 text-sm font-semibold text-emerald-700 disabled:opacity-50">{workplaceSending ? "Sending..." : "Send a new code"}</button>
            </>}
            <p className="mt-3 text-xs text-slate-500">For companies in the list, the email domain must match the company saved in Commuter details. For a company you typed, an administrator reviews your work email.</p>
          </>}
        </section>

        <section className="card p-5 sm:p-6">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <h2 className="text-lg font-extrabold">Email verification <span className="text-sm font-normal text-slate-500">(optional)</span></h2>
            {user?.email && <span className={badgeTone(user.email_verified ? "approved" : "pending")}>{user.email_verified ? "Verified" : "Not verified"}</span>}
          </div>
          <p className="mt-2 flex items-center gap-1.5 text-sm text-[#65766c]"><Icon name="mail" className="h-4 w-4" />{user?.email || "No email address added"}</p>
          {user?.email && !user.email_verified && !emailChallenge && <button type="button" onClick={requestEmailOtp} disabled={emailOtpSending} className="btn btn-outline btn-sm mt-4">{emailOtpSending ? "Sending code..." : "Send email code"}</button>}
          {emailChallenge && <form onSubmit={verifyEmailOtp} noValidate className="mt-4 space-y-3">
            {emailChallenge.dev_code && <p className="rounded-lg bg-amber-50 p-3 text-sm">Local development code: <strong>{emailChallenge.dev_code}</strong></p>}
            <input name="code" inputMode="numeric" maxLength={6} placeholder="6-digit code" aria-label="Email verification code" aria-invalid={!!emailOtpError} aria-describedby={emailOtpError ? "email-otp-error" : undefined} onChange={() => setEmailOtpError("")} className={`input ${emailOtpError ? "input-error" : ""}`} />
            <FieldError id="email-otp-error" message={emailOtpError} />
            <button disabled={emailOtpVerifying} className="btn btn-emerald btn-sm">{emailOtpVerifying ? "Verifying..." : "Verify email"}</button>
          </form>}
        </section>
        </>}

        {tab === "driver" && <section className="card p-5 sm:p-6 md:col-span-2">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div>
              <p className="eyebrow">Driver onboarding</p>
              <h2 className="mt-1 text-lg font-extrabold">{profile?.vehicle ? "Your vehicle" : "Register as a driver"}</h2>
              <p className="mt-1 text-sm text-[#65766c]">Complete workplace verification, add your vehicle, and submit your driving licence for approval.</p>
            </div>
            {profile?.vehicle && <span className={badgeTone(profile.vehicle.license_status)}>{profile.vehicle.license_status === "not_submitted" ? "Licence not submitted" : `Licence ${pretty(profile.vehicle.license_status)}`}</span>}
          </div>

          <div className="mt-5 grid gap-2 sm:grid-cols-3">
            {driverRequirements.map((requirement, index) => (
              <div key={requirement.label} className={`flex items-center gap-2 rounded-xl px-3 py-2.5 text-sm font-semibold ${requirement.met ? "bg-[#edf8f1] text-[#146c49]" : "bg-[#f5f7f5] text-[#6b7c73]"}`}>
                <span className={`grid h-6 w-6 shrink-0 place-items-center rounded-full text-xs font-extrabold ${requirement.met ? "bg-[#16845c] text-white" : "bg-[#e2e9e3] text-[#7a8b82]"}`}>{requirement.met ? <Icon name="check" className="h-3.5 w-3.5" /> : index + 1}</span>
                {requirement.label}
              </div>
            ))}
          </div>

          {profile && !profile.vehicle && !driverFormOpen && <div className="mt-5 flex flex-wrap items-center justify-between gap-4 rounded-xl bg-[#f3f8f4] p-5">
            <p className="max-w-md text-sm text-[#5d7067]">{user?.is_verified ? "Ready to share rides? Register your two- or four-wheeler, then upload your licence." : "First verify your work email above. After that, you can register your vehicle as a driver."}</p>
            <button type="button" onClick={() => setDriverFormOpen(true)} disabled={!user?.is_verified} title={user?.is_verified ? undefined : "Verify your work email first"} className="btn btn-primary btn-sm">Register as a driver</button>
          </div>}

          {profile?.vehicle && !driverFormOpen && <div className="mt-5 flex flex-wrap items-center justify-between gap-4 rounded-xl bg-[#f3f8f4] p-5">
            <div>
              <p className="font-bold">{[profile.vehicle.make, profile.vehicle.model].filter(Boolean).join(" ")}</p>
              <p className="mt-1 text-sm text-[#5d7067]">{profile.vehicle.registration_number || "Registration number not added"} · {profile.vehicle.vehicle_type === "two_wheeler" ? "Two-wheeler" : "Four-wheeler"} · {profile.vehicle.capacity} seats{profile.vehicle.color ? ` · ${profile.vehicle.color}` : ""}</p>
              {profile.vehicle.license_expiry && <p className="mt-1 text-xs text-slate-500">Licence valid until {profile.vehicle.license_expiry}</p>}
              {profile.vehicle.license_file_name && <p className="mt-1 text-xs text-slate-500">Licence file: {profile.vehicle.license_file_name}</p>}
            </div>
            <button type="button" onClick={() => setDriverFormOpen(true)} className="btn btn-outline btn-sm">Edit vehicle</button>
          </div>}

          {driverFormOpen && <form onSubmit={vehicle} noValidate className="mt-5 space-y-4">
            <h3 className="font-bold">Vehicle details</h3>
            {!profile?.vehicle && !user?.is_verified && <p className="rounded-xl border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-900">Verify your work email in Workplace verification before you register as a driver.</p>}
            <VehicleFields
              idPrefix="profile-vehicle"
              value={vehicleForm}
              errors={vehicleErrors}
              onChange={(patch) => {
                setVehicleForm((current) => ({ ...current, ...patch }));
                setVehicleErrors((current) => {
                  const next = { ...current };
                  for (const key of Object.keys(patch) as (keyof VehicleDetails)[]) delete next[key];
                  return next;
                });
              }}
              licenseNumberSet={profile?.vehicle?.license_number_set}
            />
            <p className="text-xs text-slate-500">Capacity includes only the seats available to passengers. Your make, model, colour, and registration number help commuters recognise your vehicle.</p>
            <div className="flex flex-wrap gap-3">
              <button disabled={vehicleSaving || (!profile?.vehicle && !user?.is_verified)} className="btn btn-primary btn-sm">{vehicleSaving ? "Saving..." : profile?.vehicle ? "Save vehicle changes" : "Save vehicle and continue"}</button>
              {(profile?.vehicle || driverFormOpen) && <button type="button" onClick={resetDriverForm} className="btn btn-outline btn-sm">Cancel</button>}
            </div>
          </form>}

          {profile?.vehicle && <div className="mt-6 border-t border-slate-200 pt-5">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h3 className="font-bold">Driving licence verification</h3>
              <span className="text-sm capitalize text-slate-600">{pretty(profile.vehicle.license_status)}</span>
            </div>
            {profile.vehicle.license_status === "approved" ? <p className="mt-3 flex items-center gap-2 text-sm font-semibold text-emerald-700"><Icon name="check" className="h-4 w-4" />Your driving licence has been approved.</p> : <>
              <p className="mt-2 text-sm text-[#65766c]">Upload a clear photo or PDF. An administrator will review it before you can offer rides.</p>
              <form ref={licenseFormRef} onSubmit={licenseUpload} noValidate className="mt-4 flex flex-col gap-3 sm:flex-row sm:items-end">
                <label className="block flex-1 text-sm font-semibold">Driving licence (PDF, JPG, or PNG)
                  <input name="file" type="file" accept=".pdf,.jpg,.jpeg,.png,application/pdf,image/jpeg,image/png" aria-invalid={!!licenseError} aria-describedby={licenseError ? "profile-license-error" : undefined} onChange={() => setLicenseError("")} className={`input mt-2 ${licenseError ? "input-error" : ""}`} />
                </label>
                <button disabled={licenseUploading} className="btn btn-emerald shrink-0">{licenseUploading ? "Uploading..." : profile.vehicle.license_status === "pending" ? "Replace licence" : "Upload for verification"}</button>
              </form>
              <FieldError id="profile-license-error" message={licenseError} />
            </>}
            <p className="mt-2 text-xs text-slate-500">Maximum file size: 5 MB. Your licence is stored privately and visible only to administrators.</p>
          </div>}
        </section>}
      </div>

      {confirmRemovePhoto && <ConfirmDialog title="Remove your profile photo?" message="Your profile will show your initial instead. You can upload a new photo at any time." confirmLabel="Remove photo" busy={photoUploading} onCancel={() => { if (!photoUploading) setConfirmRemovePhoto(false); }} onConfirm={() => void removePhoto()} />}
    </main>
  );
}

type AdminVerification = {
  id: number;
  user_id: number;
  name: string;
  email: string | null;
  phone: string | null;
  company: string | null;
  method: string;
  work_email: string | null;
  evidence: string | null;
  status: string;
};
type AdminLicense = {
  id: number;
  owner_id: number;
  owner_name: string;
  owner_email: string | null;
  owner_phone: string | null;
  company: string | null;
  vehicle_type: string;
  make: string | null;
  model: string;
  color: string | null;
  license_expiry: string | null;
  registration_number: string | null;
  capacity: number;
  file_name: string;
  uploaded_at: string | null;
};
type AdminOverview = {
  stats: {
    pending_verifications: number;
    pending_licenses: number;
    pending_approvals: number;
    total_users: number;
    verified_users: number;
    total_drivers: number;
    scheduled_rides: number;
    total_bookings: number;
    pending_bookings: number;
    verified_percent?: number;
  };
  pending_verifications: AdminVerification[];
  pending_licenses: AdminLicense[];
  recent_users: { id: number; name: string; role: string; company: string | null; is_verified: boolean; phone: string | null }[];
};
type AdminAnalytics = {
  days: number;
  totals: {
    users: number;
    new_users_7d: number;
    verified_users: number;
    drivers: number;
    rides: number;
    scheduled_rides: number;
    completed_rides: number;
    cancelled_rides: number;
    bookings: number;
    accepted_bookings: number;
    cancelled_bookings: number;
    pending_bookings: number;
    reviews: number;
    average_rating: number | null;
    sos_events: number;
    sos_events_7d: number;
  };
  daily: { date: string; new_users: number; rides: number; bookings: number }[];
  booking_status: Record<string, number>;
  top_routes: { origin: string; destination: string; rides: number; bookings: number }[];
  recent_sos: { id: number; user_id: number; user_name: string; ride_id: number | null; booking_id: number | null; created_at: string }[];
};
type AdminUser = { id: number; name: string; email: string | null; phone: string | null; role: string; company: string | null; is_verified: boolean; status: string };
type AuditItem = { id: number; actor_id: number | null; action: string; target_type: string | null; target_id: string | null; ip_address: string | null; detail: Record<string, unknown> | null; created_at: string };

function Admin({ setMessage }: { setMessage: MessageHandler }) {
  const [data, setData] = useState<AdminOverview | null>(null);
  const [analytics, setAnalytics] = useState<AdminAnalytics | null>(null);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState<string | null>(null);
  const [verificationSearch, setVerificationSearch] = useState("");
  const [licenseSearch, setLicenseSearch] = useState("");
  const [confirm, setConfirm] = useState<{ kind: "verification" | "license"; id: number; approved: boolean; name: string } | null>(null);
  const [userQuery, setUserQuery] = useState("");
  const [usersData, setUsersData] = useState<{ total: number; items: AdminUser[] } | null>(null);
  const [auditItems, setAuditItems] = useState<AuditItem[]>([]);
  const [auditExpanded, setAuditExpanded] = useState(false);

  const reload = useCallback(async () => {
    try {
      setData(await api("/admin/overview"));
      setAnalytics(await api("/admin/analytics?days=14"));
    } catch (error) { setMessage(error instanceof Error ? error.message : "Could not load admin dashboard", "error"); }
    finally { setLoading(false); }
  }, [setMessage]);

  const loadAudit = useCallback(async () => {
    try {
      const result = await api(`/admin/audit-logs?limit=${auditExpanded ? 50 : 12}`);
      setAuditItems(result.items);
    } catch {
      // The audit list is secondary; the rest of the dashboard still works.
    }
  }, [auditExpanded]);

  const loadUsers = useCallback(async (query: string) => {
    try {
      const params = new URLSearchParams({ limit: "10" });
      if (query.trim()) params.set("q", query.trim());
      setUsersData(await api(`/admin/users?${params}`));
    } catch (error) { setMessage(error instanceof Error ? error.message : "Could not load users", "error"); }
  }, [setMessage]);

  useEffect(() => {
    let active = true;
    api("/admin/overview")
      .then((result) => { if (active) setData(result); })
      .catch((error: unknown) => setMessage(error instanceof Error ? error.message : "Could not load admin dashboard", "error"))
      .finally(() => { if (active) setLoading(false); });
    api("/admin/analytics?days=14")
      .then((result) => { if (active) setAnalytics(result); })
      .catch(() => { /* Analytics is secondary; the rest of the dashboard still works. */ });
    return () => { active = false; };
  }, [setMessage]);

  useEffect(() => {
    let active = true;
    api(`/admin/audit-logs?limit=${auditExpanded ? 50 : 12}`)
      .then((result) => { if (active) setAuditItems(result.items); })
      .catch(() => { /* Secondary panel. */ });
    return () => { active = false; };
  }, [auditExpanded]);

  useEffect(() => {
    let active = true;
    api("/admin/users?limit=10")
      .then((result) => { if (active) setUsersData(result); })
      .catch(() => { /* Users table stays empty until a search. */ });
    return () => { active = false; };
  }, []);

  async function decide(id: number, approved: boolean) {
    setBusy(`verification-${id}`);
    try {
      await api(`/admin/verifications/${id}/decision?approved=${approved}`, { method: "POST" });
      setMessage(approved ? "Workplace verification approved." : "Workplace verification rejected.");
      setConfirm(null);
      await reload();
      await loadAudit();
    } catch (error) { setMessage(error instanceof Error ? error.message : "Decision failed", "error"); }
    finally { setBusy(null); }
  }

  async function decideLicense(id: number, approved: boolean) {
    setBusy(`license-${id}`);
    try {
      await api(`/admin/licenses/${id}/decision?approved=${approved}`, { method: "POST" });
      setMessage(approved ? "Driving licence approved." : "Driving licence rejected.");
      setConfirm(null);
      await reload();
      await loadAudit();
    } catch (error) { setMessage(error instanceof Error ? error.message : "Decision failed", "error"); }
    finally { setBusy(null); }
  }

  const filteredVerifications = useMemo(() => {
    const term = verificationSearch.trim().toLowerCase();
    if (!data || !term) return data?.pending_verifications ?? [];
    return data.pending_verifications.filter((item) =>
      [item.name, item.email, item.phone, item.company, item.work_email, item.evidence].some((value) => value?.toLowerCase().includes(term)),
    );
  }, [data, verificationSearch]);
  const filteredLicenses = useMemo(() => {
    const term = licenseSearch.trim().toLowerCase();
    if (!data || !term) return data?.pending_licenses ?? [];
    return data.pending_licenses.filter((item) =>
      [item.owner_name, item.owner_email, item.owner_phone, item.company, item.make, item.model, item.registration_number].some((value) => value?.toLowerCase().includes(term)),
    );
  }, [data, licenseSearch]);

  function searchUsers(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    void loadUsers(userQuery);
  }

  async function openLicense(id: number) {
    const documentWindow = window.open("about:blank", "_blank");
    if (!documentWindow) {
      setMessage("Allow pop-ups to view the driving licence.", "info");
      return;
    }
    documentWindow.opener = null;
    try {
      const response = await fetch(`/api/admin/licenses/${id}/document`, {
        credentials: "same-origin",
      });
      if (!response.ok) throw new Error("Could not open driving licence");
      const url = URL.createObjectURL(await response.blob());
      documentWindow.location.replace(url);
      window.setTimeout(() => URL.revokeObjectURL(url), 60_000);
    } catch (error) {
      documentWindow.close();
      setMessage(error instanceof Error ? error.message : "Could not open driving licence", "error");
    }
  }

  const stats = data?.stats;
  const analyticsMax = analytics ? Math.max(1, ...analytics.daily.map((day) => Math.max(day.new_users, day.rides, day.bookings))) : 1;
  const analyticsPeak = analytics ? Math.max(0, ...analytics.daily.map((day) => day.new_users + day.rides + day.bookings)) : 0;
  const statCards = stats ? [
    { label: "Pending approvals", value: stats.pending_approvals, hint: "Needs your review", tone: "amber", icon: "alert" as const },
    { label: "Workplace verifications", value: stats.pending_verifications, hint: "Pending requests", tone: "amber", icon: "building" as const },
    { label: "Driving licences", value: stats.pending_licenses, hint: "Documents to review", tone: "amber", icon: "shield" as const },
    { label: "Total users", value: stats.total_users, hint: `${stats.verified_users} verified · ${stats.verified_percent ?? 0}% of users`, tone: "slate", icon: "users" as const },
    { label: "Drivers", value: stats.total_drivers, hint: "Registered drivers", tone: "green", icon: "car" as const },
    { label: "Scheduled rides", value: stats.scheduled_rides, hint: `${stats.pending_bookings} booking requests`, tone: "green", icon: "route" as const },
  ] : [];
  const statTone: Record<string, string> = {
    amber: "border-amber-200 bg-amber-50",
    green: "border-[#cfe5d6] bg-[#f1f9f3]",
    slate: "border-[#e2e9e3] bg-white",
  };

  return (
    <main className="page-shell max-w-6xl">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <p className="eyebrow">Administration</p>
          <h1 className="page-title">Admin dashboard</h1>
          <p className="mt-2 text-[#64766c]">See pending approvals at a glance, then review workplace verification and driving licence requests.</p>
        </div>
        <button type="button" onClick={() => { setLoading(true); void reload(); }} disabled={loading} className="btn btn-outline btn-sm"><Icon name="refresh" className="h-4 w-4" />Refresh</button>
      </div>

      {loading && !data && <div className="mt-8 grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
        {[1, 2, 3, 4, 5, 6].map((item) => <div key={item} className="card p-5" aria-hidden="true"><div className="skeleton h-4 w-1/2" /><div className="skeleton mt-3 h-8 w-20" /><div className="skeleton mt-2 h-3 w-2/3" /></div>)}
        <p className="sr-only" role="status">Loading admin dashboard...</p>
      </div>}

      {data && <>
        <section className="mt-7 grid gap-4 sm:grid-cols-2 lg:grid-cols-3" aria-label="Overview">
          {statCards.map((card) => (
            <article key={card.label} className={`rounded-2xl border p-5 shadow-sm ${statTone[card.tone]}`}>
              <div className="flex items-start justify-between gap-3">
                <p className="text-xs font-bold uppercase tracking-[0.12em] text-[#5d7067]">{card.label}</p>
                <span className={`grid h-9 w-9 shrink-0 place-items-center rounded-xl ${card.tone === "amber" ? "bg-amber-100 text-amber-800" : "bg-[#e8f4eb] text-[#16845c]"}`}><Icon name={card.icon} className="h-5 w-5" /></span>
              </div>
              <p className={`mt-3 text-3xl font-extrabold tracking-tight ${card.tone === "amber" ? "text-[#7a4a06]" : "text-[#172b23]"}`}>{card.value}</p>
              <p className="mt-1 text-xs font-semibold text-[#65766c]">{card.hint}</p>
            </article>
          ))}
        </section>

        {analytics && <section className="mt-10" id="analytics" aria-label="Platform analytics">
          <div className="flex flex-wrap items-end justify-between gap-3">
            <div>
              <h2 className="text-xl font-extrabold">Platform analytics</h2>
              <p className="mt-1 text-sm text-[#64766c]">Sign-ups, rides, bookings, reviews, and safety alerts from the last {analytics.days} days.</p>
            </div>
            <div className="flex flex-wrap gap-3 text-[11px] font-bold text-[#5d7067]">
              <span className="inline-flex items-center gap-1.5"><span className="analytics-swatch bg-[#16845c]" />New users</span>
              <span className="inline-flex items-center gap-1.5"><span className="analytics-swatch bg-[#4f8fbe]" />Rides</span>
              <span className="inline-flex items-center gap-1.5"><span className="analytics-swatch bg-[#e2a43a]" />Bookings</span>
            </div>
          </div>

          <div className="mt-4 grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            {[
              { label: "New users (7 days)", value: analytics.totals.new_users_7d, hint: `${analytics.totals.users} total · ${analytics.totals.verified_users} verified` },
              { label: "Completed rides", value: analytics.totals.completed_rides, hint: `${analytics.totals.scheduled_rides} scheduled · ${analytics.totals.cancelled_rides} cancelled` },
              { label: "Bookings", value: analytics.totals.bookings, hint: `${analytics.totals.accepted_bookings} accepted · ${analytics.totals.cancelled_bookings} cancelled` },
              { label: "Reviews", value: analytics.totals.reviews, hint: analytics.totals.average_rating != null ? `${analytics.totals.average_rating.toFixed(1)} average rating` : "No ratings yet" },
            ].map((card) => <article key={card.label} className="rounded-2xl border border-[#e2e9e3] bg-white p-4 shadow-sm">
              <p className="text-xs font-bold uppercase tracking-[0.12em] text-[#5d7067]">{card.label}</p>
              <p className="mt-2 text-2xl font-extrabold tracking-tight text-[#172b23]">{card.value}</p>
              <p className="mt-1 text-xs font-semibold text-[#65766c]">{card.hint}</p>
            </article>)}
          </div>

          <div className="card mt-4 p-5">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h3 className="text-base font-extrabold">Daily activity</h3>
              <span className="text-xs font-semibold text-[#7a8b82]">Peak day: {analyticsPeak} {analyticsPeak === 1 ? "activity" : "activities"}</span>
            </div>
            <div
              className="analytics-chart mt-4"
              role="img"
              aria-label={`Daily activity for the last ${analytics.days} days. ${analytics.daily.reduce((sum, day) => sum + day.new_users, 0)} new users, ${analytics.daily.reduce((sum, day) => sum + day.rides, 0)} rides, and ${analytics.daily.reduce((sum, day) => sum + day.bookings, 0)} bookings.`}
            >
              {analytics.daily.map((day) => (
                <div key={day.date} className="analytics-day" title={`${day.date}: ${day.new_users} new users, ${day.rides} rides, ${day.bookings} bookings`}>
                  <div className="analytics-bars">
                    <span className="analytics-bar bg-[#16845c]" style={{ height: `${day.new_users ? Math.max(6, (day.new_users / analyticsMax) * 100) : 0}%` }} />
                    <span className="analytics-bar bg-[#4f8fbe]" style={{ height: `${day.rides ? Math.max(6, (day.rides / analyticsMax) * 100) : 0}%` }} />
                    <span className="analytics-bar bg-[#e2a43a]" style={{ height: `${day.bookings ? Math.max(6, (day.bookings / analyticsMax) * 100) : 0}%` }} />
                  </div>
                  <span className="analytics-day-label">{day.date.slice(5).replace("-", "/")}</span>
                </div>
              ))}
            </div>
          </div>

          <div className="mt-4 grid gap-4 lg:grid-cols-2">
            <div className="card p-5">
              <h3 className="text-base font-extrabold">Bookings by status</h3>
              <div className="mt-3 flex flex-wrap gap-2">
                {Object.entries(analytics.booking_status).length
                  ? Object.entries(analytics.booking_status).map(([status, total]) => <span key={status} className="inline-flex items-center gap-2 rounded-full border border-[#e2e9e3] bg-[#fbfcfa] px-3 py-1.5 text-xs font-bold text-[#31443a]">{pretty(status)}<span className="rounded-full bg-[#e8f4eb] px-1.5 text-[#126b4b]">{total}</span></span>)
                  : <p className="text-sm text-[#64766c]">No bookings yet.</p>}
              </div>
              <h3 className="mt-5 text-base font-extrabold">Frequent routes</h3>
              <ul className="mt-3 space-y-2">
                {analytics.top_routes.map((route) => <li key={`${route.origin}-${route.destination}`} className="flex items-center justify-between gap-3 rounded-xl border border-[#e2e9e3] bg-[#fbfcfa] px-3 py-2 text-sm">
                  <span className="min-w-0 truncate font-semibold text-[#31443a]">{route.origin} → {route.destination}</span>
                  <span className="shrink-0 text-xs font-bold text-[#5d7067]">{route.rides} {route.rides === 1 ? "ride" : "rides"} · {route.bookings} {route.bookings === 1 ? "booking" : "bookings"}</span>
                </li>)}
                {!analytics.top_routes.length && <li className="text-sm text-[#64766c]">No routes published yet.</li>}
              </ul>
            </div>
            <div className="card p-5">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h3 className="text-base font-extrabold">Recent safety alerts</h3>
                <span className={analytics.totals.sos_events_7d ? "badge badge-red" : "badge badge-green"}>{analytics.totals.sos_events_7d} in 7 days</span>
              </div>
              <p className="mt-1 text-xs text-[#7a8b82]">Alerts raised from ride chats. Notes and locations stay in the private safety record.</p>
              <ul className="mt-3 space-y-2">
                {analytics.recent_sos.map((alert) => <li key={alert.id} className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-[#e2e9e3] bg-[#fbfcfa] px-3 py-2 text-sm">
                  <span className="font-semibold text-[#31443a]">{alert.user_name}</span>
                  <span className="text-xs text-[#65766c]">{timeAgo(alert.created_at)} · {alert.booking_id ? `booking ${alert.booking_id}` : alert.ride_id ? `ride ${alert.ride_id}` : "general"}</span>
                </li>)}
                {!analytics.recent_sos.length && <li className="text-sm text-[#64766c]">No safety alerts recorded.</li>}
              </ul>
            </div>
          </div>
        </section>}

        <section className="mt-10" id="verifications">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex items-center gap-3">
              <h2 className="text-xl font-extrabold">Workplace verifications</h2>
              <span className={data.pending_verifications.length ? "badge badge-amber" : "badge badge-green"}>{data.pending_verifications.length} pending</span>
            </div>
            <a href="#licenses" className="btn btn-outline btn-sm">Go to licence reviews</a>
          </div>
          <div className="mt-4 flex flex-wrap items-center justify-between gap-3">
            <label className="w-full max-w-sm text-sm font-semibold">
              <span className="sr-only">Search workplace verifications</span>
              <input type="search" value={verificationSearch} onChange={(event) => setVerificationSearch(event.target.value)} placeholder="Search name, company, or work email" className="input !min-h-11" />
            </label>
            {verificationSearch && <p className="text-sm text-[#5d7067]" role="status">{filteredVerifications.length} of {data.pending_verifications.length} shown</p>}
          </div>
          <div className="mt-4 grid gap-4">{filteredVerifications.map((item) => <article key={item.id} className="card p-5 sm:p-6">
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div>
                <p className="font-bold">{item.name}</p>
                <p className="mt-1 text-sm text-[#65766c]">{item.company || "No company selected"}{item.email ? ` · ${item.email}` : ""}{item.phone ? ` · ${item.phone}` : ""}</p>
              </div>
              <span className="badge badge-amber">Pending</span>
            </div>
            {item.work_email && <p className="mt-3 inline-flex items-center gap-1.5 text-sm font-semibold text-[#31443a]"><Icon name="mail" className="h-4 w-4 text-[#16845c]" />{item.work_email}</p>}
            <p className="mt-2 whitespace-pre-wrap break-words rounded-xl bg-[#f7faf8] px-4 py-3 text-sm text-[#5d7067]">{item.evidence || "No evidence added"}</p>
            <div className="mt-4 flex flex-wrap gap-2">
              <button disabled={busy === `verification-${item.id}`} onClick={() => setConfirm({ kind: "verification", id: item.id, approved: true, name: item.name })} className="btn btn-emerald btn-sm">{busy === `verification-${item.id}` ? "Saving..." : "Approve"}</button>
              <button disabled={busy === `verification-${item.id}`} onClick={() => setConfirm({ kind: "verification", id: item.id, approved: false, name: item.name })} className="btn btn-outline btn-sm">Reject</button>
            </div>
          </article>)}
            {!data.pending_verifications.length && <p className="card border-dashed p-6 text-center text-sm text-[#64766c]">No pending verification requests.</p>}
            {data.pending_verifications.length > 0 && !filteredVerifications.length && <p className="card border-dashed p-6 text-center text-sm text-[#64766c]">No pending verification matches “{verificationSearch}”.</p>}
          </div>
        </section>

        <section className="mt-10" id="licenses">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex items-center gap-3">
              <h2 className="text-xl font-extrabold">Driving licence reviews</h2>
              <span className={data.pending_licenses.length ? "badge badge-amber" : "badge badge-green"}>{data.pending_licenses.length} pending</span>
            </div>
            <a href="#verifications" className="btn btn-outline btn-sm">Back to verifications</a>
          </div>
          <div className="mt-4 flex flex-wrap items-center justify-between gap-3">
            <label className="w-full max-w-sm text-sm font-semibold">
              <span className="sr-only">Search driving licence reviews</span>
              <input type="search" value={licenseSearch} onChange={(event) => setLicenseSearch(event.target.value)} placeholder="Search driver, company, or vehicle" className="input !min-h-11" />
            </label>
            {licenseSearch && <p className="text-sm text-[#5d7067]" role="status">{filteredLicenses.length} of {data.pending_licenses.length} shown</p>}
          </div>
          <div className="mt-4 grid gap-4">{filteredLicenses.map((license) => <article key={license.id} className="card p-5 sm:p-6">
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div>
                <p className="font-bold">{license.owner_name} · {[license.make, license.model].filter(Boolean).join(" ")}</p>
                <p className="mt-1 text-sm text-[#65766c]">{license.company || "No company"}{license.owner_phone ? ` · ${license.owner_phone}` : ""}{license.owner_email ? ` · ${license.owner_email}` : ""}</p>
                <p className="mt-1 text-sm text-[#65766c]">{license.vehicle_type === "two_wheeler" ? "Two-wheeler" : "Four-wheeler"} · {license.registration_number || "No registration number"} · {license.capacity} seats{license.color ? ` · ${license.color}` : ""}{license.license_expiry ? ` · Licence valid to ${license.license_expiry}` : ""}</p>
                {license.uploaded_at && <p className="mt-1 inline-flex items-center gap-1.5 text-xs text-[#7a8b82]"><Icon name="clock" className="h-3.5 w-3.5" />Uploaded {formatDeparture(license.uploaded_at)}</p>}
              </div>
              <span className="badge badge-amber">Pending</span>
            </div>
            <div className="mt-4 flex flex-wrap gap-2">
              <button onClick={() => openLicense(license.id)} className="btn btn-outline btn-sm">View document</button>
              <button disabled={busy === `license-${license.id}`} onClick={() => setConfirm({ kind: "license", id: license.id, approved: true, name: license.owner_name })} className="btn btn-emerald btn-sm">{busy === `license-${license.id}` ? "Saving..." : "Approve"}</button>
              <button disabled={busy === `license-${license.id}`} onClick={() => setConfirm({ kind: "license", id: license.id, approved: false, name: license.owner_name })} className="btn btn-outline btn-sm">Reject</button>
            </div>
          </article>)}
            {!data.pending_licenses.length && <p className="card border-dashed p-6 text-center text-sm text-[#64766c]">No pending driving licences.</p>}
            {data.pending_licenses.length > 0 && !filteredLicenses.length && <p className="card border-dashed p-6 text-center text-sm text-[#64766c]">No pending licence matches “{licenseSearch}”.</p>}
          </div>
        </section>

        <section className="mt-10">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <h2 className="text-xl font-extrabold">Users</h2>
              <p className="mt-1 text-sm text-[#64766c]">Search accounts by name, email, or phone number.</p>
            </div>
            <form onSubmit={searchUsers} className="flex w-full gap-2 sm:w-auto" role="search">
              <label className="min-w-0 flex-1 sm:w-72">
                <span className="sr-only">Search users</span>
                <input type="search" value={userQuery} onChange={(event) => setUserQuery(event.target.value)} placeholder="Search users" className="input !min-h-11" />
              </label>
              <button className="btn btn-primary btn-sm shrink-0">Search</button>
            </form>
          </div>
          <div className="card mt-4 overflow-x-auto">
            <table className="admin-table">
              <thead><tr><th>User</th><th>Contact</th><th>Role</th><th>Company</th><th>Status</th></tr></thead>
              <tbody>
                {(usersData?.items ?? []).map((account) => <tr key={account.id}>
                  <td><span className="flex items-center gap-2.5"><span className="avatar h-8 w-8 text-xs" aria-hidden="true">{account.name.trim().charAt(0).toUpperCase()}</span><span className="font-bold text-[#243a30]">{account.name}</span></span></td>
                  <td><span className="block">{account.email || "—"}</span>{account.phone && <span className="block text-xs text-[#7a8b82]">{account.phone}</span>}</td>
                  <td><span className="badge badge-slate">{pretty(account.role)}</span></td>
                  <td>{account.company || "—"}</td>
                  <td><span className={account.is_verified ? "badge badge-green" : "badge badge-amber"}>{account.is_verified ? "Verified" : "Unverified"}</span></td>
                </tr>)}
              </tbody>
            </table>
            {usersData && !usersData.items.length && <p className="p-5 text-center text-sm text-[#64766c]">No user matches this search.</p>}
            {!usersData && <p className="p-5 text-center text-sm text-[#64766c]">Loading users...</p>}
          </div>
          {usersData && usersData.total > usersData.items.length && <p className="mt-2 text-xs text-[#7a8b82]">Showing {usersData.items.length} of {usersData.total} matching users. Refine the search to narrow the list.</p>}
        </section>

        <section className="mt-10">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <h2 className="text-xl font-extrabold">Recent security activity</h2>
              <p className="mt-1 text-sm text-[#64766c]">Audit trail for sign-ins, bookings, rides, and admin decisions.</p>
            </div>
            <button type="button" onClick={() => setAuditExpanded((value) => !value)} className="btn btn-outline btn-sm">{auditExpanded ? "Show recent only" : "Show more"}</button>
          </div>
          <div className="card mt-4 overflow-x-auto">
            <table className="admin-table">
              <thead><tr><th>When</th><th>Action</th><th>Target</th><th>IP address</th></tr></thead>
              <tbody>
                {auditItems.map((item) => <tr key={item.id}>
                  <td className="whitespace-nowrap">{timeAgo(item.created_at)}</td>
                  <td><code className="rounded bg-[#f1f5f2] px-1.5 py-0.5 text-xs font-semibold text-[#31443a]">{item.action}</code></td>
                  <td>{item.target_type ? `${item.target_type} ${item.target_id ?? ""}`.trim() : "—"}</td>
                  <td className="whitespace-nowrap text-xs text-[#7a8b82]">{item.ip_address || "—"}</td>
                </tr>)}
              </tbody>
            </table>
            {!auditItems.length && <p className="p-5 text-center text-sm text-[#64766c]">No activity recorded yet.</p>}
          </div>
        </section>
      </>}

      {confirm && <ConfirmDialog
        title={confirm.approved ? `Approve ${confirm.kind === "license" ? "driving licence" : "workplace verification"} for ${confirm.name}?` : `Reject ${confirm.kind === "license" ? "driving licence" : "workplace verification"} for ${confirm.name}?`}
        message={confirm.approved ? (confirm.kind === "license" ? "The driver is notified and can publish rides." : "The commuter is notified and can book or offer rides.") : "The user is notified and can submit corrected details or documents."}
        confirmLabel={confirm.approved ? "Approve" : "Reject"}
        tone={confirm.approved ? "primary" : "danger"}
        busy={busy === `${confirm.kind === "license" ? "license" : "verification"}-${confirm.id}`}
        onCancel={() => { if (!busy) setConfirm(null); }}
        onConfirm={() => { if (confirm.kind === "license") void decideLicense(confirm.id, confirm.approved); else void decide(confirm.id, confirm.approved); }}
      />}
    </main>
  );
}

export default App;
