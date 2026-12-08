/** Store policies. Kept identical to AURA's knowledge base (aura/backend/uploads), which answers from them. */
export const SHIPPING = {
  standard: { label: "Standard Delivery", days: "4-7 business days", fee: 200, freeAbove: 2000, cities: null as string[] | null },
  express: { label: "Express Delivery", days: "1-2 business days", fee: 500, freeAbove: null,
    cities: ["Karachi", "Lahore", "Islamabad", "Rawalpindi", "Faisalabad", "Multan"] },
  same_day: { label: "Same-Day Delivery", days: "Today (orders before 12 PM)", fee: 800, freeAbove: null,
    cities: ["Karachi", "Lahore", "Islamabad"] },
} as const;

export function shippingFee(method: keyof typeof SHIPPING, subtotal: number) {
  const m = SHIPPING[method];
  return m.freeAbove !== null && subtotal >= m.freeAbove ? 0 : m.fee;
}

export const CITIES = ["Karachi", "Lahore", "Islamabad", "Rawalpindi", "Faisalabad", "Multan", "Peshawar", "Hyderabad",
  "Sialkot", "Gujranwala", "Quetta", "Bahawalpur", "Sargodha", "Abbottabad", "Other"];

export const RETURN_WINDOW_DAYS = 7;
export const CANCEL_WINDOW_HOURS = 2;
export const COD_LIMIT = 50000;
export const RETURN_REASONS = ["Wrong size", "Damaged or defective", "Not as described", "Wrong item received", "Incomplete order"];

export const formatPrice = (n: number) => `Rs. ${n.toLocaleString("en-PK")}`;
