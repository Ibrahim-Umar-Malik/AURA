import Link from "next/link";
import { notFound } from "next/navigation";

type Section = { h: string; p?: string[]; list?: string[]; id?: string; table?: string[][] };
const PAGES: Record<string, { title: string; intro: string; sections: Section[] }> = {
  shipping: {
    title: "Shipping & delivery",
    intro: "We deliver to every city and town in Pakistan. Choose a delivery option at checkout.",
    sections: [
      { h: "Delivery options", table: [
        ["Option", "Time", "Cost", "Where"],
        ["Standard", "4-7 business days (remote areas 7-10)", "Rs. 200, free over Rs. 2,000", "All of Pakistan"],
        ["Express", "1-2 business days", "Rs. 500", "Karachi, Lahore, Islamabad, Rawalpindi, Faisalabad, Multan"],
        ["Same-Day", "Same day for orders before 12 PM", "Rs. 800", "Karachi, Lahore, Islamabad (not Sundays/holidays)"],
      ] },
      { h: "Tracking", p: ["Once your order is dispatched you get a courier name and tracking number. Follow it under My Account, on the Track Order page, or ask AURA in the chat."] },
      { h: "Missed deliveries", p: ["The courier makes up to 3 attempts on consecutive business days and calls before each one. After 3 failed attempts the parcel returns to our warehouse; re-delivery costs Rs. 150."] },
      { h: "Delays", p: ["During big sales delivery can take 2-3 extra business days. If tracking hasn't updated for more than 48 hours, contact us with your order number."] },
    ],
  },
  returns: {
    title: "Returns & refunds",
    intro: "Not quite right? Return it within 7 days of delivery.",
    sections: [
      { h: "What can be returned", list: [
        "Items returned within 7 days of delivery, unworn, with tags attached",
        "Wrong size, damaged or defective, not as described, wrong or missing items",
        "Not returnable: socks, caps and other items marked Final Sale",
      ] },
      { h: "How to return", list: [
        "Go to My Account, open the order and choose Return this item (or ask AURA to start it for you in the chat)",
        "Pick a reason and Home Pickup or Drop-off (both free)",
        "You get a Return ID straight away; pickups are scheduled within 1-2 business days",
      ] },
      { h: "Refunds", p: ["Returns are inspected within 2-3 business days of reaching our warehouse. Cash-on-delivery orders are refunded by bank transfer within 5-7 business days of approval; we'll ask for your account title and IBAN."] },
      { h: "Exchanges", p: ["We don't do direct exchanges. Return the item and place a new order for the size or colour you want."] },
    ],
  },
  faq: {
    title: "Frequently asked questions",
    intro: "Quick answers. For anything about a specific order, sign in and ask AURA.",
    sections: [
      { h: "Can I cancel my order?", p: ["Yes, within 2 hours of placing it while it's Pending or Confirmed: My Account > the order > Cancel order. After that, wait for delivery and return it."] },
      { h: "How do I pay?", p: ["Cash on delivery, for orders up to Rs. 50,000. This is a demo store, so no online payments are taken."] },
      { h: "Do you deliver internationally?", p: ["Not yet; we deliver within Pakistan only."] },
      { h: "Size guide", id: "sizes", table: [
        ["Size", "Chest (in)", "Waist (in)", "Fits"],
        ["XS", "33-35", "26-28", "Slim build"], ["S", "35-37", "28-30", ""], ["M", "38-40", "31-33", "Most popular"],
        ["L", "41-43", "34-36", ""], ["XL", "44-46", "37-39", ""], ["XXL", "47-49", "40-42", "Men only"],
      ] },
      { h: "Jeans sizes", p: ["Jeans and chinos use waist sizes in inches (28-36 for men, 24-32 for women). Between sizes? Pick the larger one for relaxed fits."] },
      { h: "Kids sizes", p: ["Kids sizes go by age (2-3Y to 10-11Y); juniors by year (12Y-15Y)."] },
    ],
  },
  contact: {
    title: "Help & contact",
    intro: "AURA, our support assistant, is in the chat bubble at the bottom of every page, day and night.",
    sections: [
      { h: "Talk to a person", p: ["Our support team is online Monday to Saturday, 9 AM to 9 PM. Ask AURA to connect you, or email support@aurawear.example. We reply within 24 hours on business days."] },
      { h: "Have your order number ready", p: ["It looks like ORD-2026-000123 and is on your confirmation page and in My Account."] },
    ],
  },
  about: {
    title: "About AURA Wear",
    intro: "AURA Wear is a demo clothing store built for a final-year university project.",
    sections: [
      { h: "Why it exists", p: ["The store gives AURA, an AI customer-support assistant, a real catalogue, real orders and real customers to help. Orders are real records in our database, but no payments are taken and nothing is shipped."] },
      { h: "The products", p: ["Every product, name and illustration here is original to this project."] },
    ],
  },
  privacy: {
    title: "Privacy notice",
    intro: "What we store and why. Last updated December 2026.",
    sections: [
      { h: "What we store", list: [
        "Your account details (name, email, hashed password) and delivery details you enter at checkout",
        "Your orders, carts and returns",
        "Chats with AURA, including voice messages if you send them, and AURA's analysis of each message (topic and sentiment)",
        "Anonymous browsing events (pages and products viewed) linked to a random cookie id",
      ] },
      { h: "Why", p: ["To run the store, to let AURA answer questions about your own orders, and for anonymised analytics in a university final-year project report."] },
      { h: "Who sees it", p: ["The project team and evaluators through the admin dashboard. AURA only ever shows you your own orders. Voice messages are transcribed by ElevenLabs; replies are generated by a self-hosted model."] },
      { h: "Your choices", p: ["Don't share sensitive information (card numbers, CNIC, passwords) in chat. To have your data deleted, email privacy@aurawear.example."] },
    ],
  },
};

export function generateStaticParams() {
  return Object.keys(PAGES).map((page) => ({ page }));
}

export async function generateMetadata(props: PageProps<"/help/[page]">) {
  return { title: PAGES[(await props.params).page]?.title ?? "Help" };
}

export default async function HelpPage(props: PageProps<"/help/[page]">) {
  const page = PAGES[(await props.params).page];
  if (!page) notFound();
  return (
    <div className="mx-auto max-w-3xl px-4 py-12">
      <p className="eyebrow"><Link href="/help/contact">Help</Link></p>
      <h1 className="font-display text-4xl font-extrabold mt-2">{page.title}</h1>
      <p className="text-muted mt-3">{page.intro}</p>
      <div className="mt-10 space-y-10">
        {page.sections.map((s) => (
          <section key={s.h} id={s.id} className="scroll-mt-24">
            <h2 className="font-semibold text-lg">{s.h}</h2>
            {s.p?.map((t) => <p key={t} className="text-sm leading-relaxed mt-2">{t}</p>)}
            {s.list && <ul className="list-disc pl-5 mt-2 space-y-1 text-sm">{s.list.map((t) => <li key={t}>{t}</li>)}</ul>}
            {s.table && (
              <div className="overflow-x-auto mt-3">
                <table className="w-full text-sm border border-line">
                  <thead className="bg-mist"><tr>{s.table[0].map((h) => <th key={h} className="text-left p-2 font-semibold">{h}</th>)}</tr></thead>
                  <tbody>{s.table.slice(1).map((r) => <tr key={r[0]} className="border-t border-line">{r.map((c, i) => <td key={i} className="p-2">{c}</td>)}</tr>)}</tbody>
                </table>
              </div>
            )}
          </section>
        ))}
      </div>
    </div>
  );
}
