/**
 * AURA Wear catalogue: original products used to seed the store. Prices in PKR.
 * Each product gets one variant per colour x size with its own SKU and stock level.
 */
export type Dept = "men" | "women" | "kids" | "juniors" | "accessories";

export const COLORS: Record<string, string> = {
  Black: "#1f1f22", White: "#f4f4f1", Navy: "#1e2a44", Olive: "#5b6236", Charcoal: "#3d3f44",
  Grey: "#9a9ca1", Beige: "#d8c8ac", Maroon: "#6b1f2a", "Sky Blue": "#8fb8de", Rust: "#b4532a",
  "Light Wash": "#8ea9c8", "Dark Wash": "#2f4766", Khaki: "#b8a37a", Mustard: "#cf9b2e",
  Blush: "#e8b4b0", Lilac: "#b9a6d3", Sage: "#a3b49a", Cream: "#efe6d2", Teal: "#2c6e6a",
  Red: "#b8312f", Brown: "#6e4b33",
};

export const CATEGORIES: { slug: string; name: string; department: Dept }[] = [
  { slug: "men-t-shirts", name: "T-Shirts", department: "men" },
  { slug: "men-polos", name: "Polos", department: "men" },
  { slug: "men-shirts", name: "Shirts", department: "men" },
  { slug: "men-hoodies", name: "Hoodies & Sweatshirts", department: "men" },
  { slug: "men-jackets", name: "Jackets", department: "men" },
  { slug: "men-jeans", name: "Jeans", department: "men" },
  { slug: "men-trousers", name: "Trousers & Joggers", department: "men" },
  { slug: "men-shorts", name: "Shorts", department: "men" },
  { slug: "women-tops", name: "Tops", department: "women" },
  { slug: "women-t-shirts", name: "T-Shirts", department: "women" },
  { slug: "women-dresses", name: "Dresses", department: "women" },
  { slug: "women-shirts", name: "Shirts", department: "women" },
  { slug: "women-hoodies", name: "Hoodies & Sweatshirts", department: "women" },
  { slug: "women-jeans", name: "Jeans", department: "women" },
  { slug: "women-trousers", name: "Trousers", department: "women" },
  { slug: "women-skirts", name: "Skirts", department: "women" },
  { slug: "kids-t-shirts", name: "T-Shirts", department: "kids" },
  { slug: "kids-hoodies", name: "Hoodies", department: "kids" },
  { slug: "kids-bottoms", name: "Jeans & Shorts", department: "kids" },
  { slug: "juniors-t-shirts", name: "T-Shirts", department: "juniors" },
  { slug: "juniors-hoodies", name: "Hoodies", department: "juniors" },
  { slug: "juniors-joggers", name: "Joggers", department: "juniors" },
  { slug: "accessories-caps", name: "Caps", department: "accessories" },
  { slug: "accessories-bags", name: "Bags", department: "accessories" },
  { slug: "accessories-socks", name: "Socks", department: "accessories" },
  { slug: "accessories-belts", name: "Belts", department: "accessories" },
];

const ADULT = ["XS", "S", "M", "L", "XL"];
const MEN = ["S", "M", "L", "XL", "XXL"];
const WAIST = ["28", "30", "32", "34", "36"];
const W_WAIST = ["24", "26", "28", "30", "32"];
const KIDS = ["2-3Y", "4-5Y", "6-7Y", "8-9Y", "10-11Y"];
const JUNIOR = ["12Y", "13Y", "14Y", "15Y"];
const ONE = ["One Size"];
const SOCKS = ["S/M", "L/XL"];
const BELT = ["30", "32", "34", "36"];

export interface ProductSeed {
  name: string;
  category: string;
  garment: string;
  price: number;
  sale?: number;            // sale price (compareAt = price)
  colors: string[];
  sizes: string[];
  material: string;
  fit?: string;
  description: string;
  isNew?: boolean;
  finalSale?: boolean;
}

const COTTON = "100% cotton jersey, 180 GSM";
const CARE_NOTE = "Machine wash cold inside out. Do not bleach. Tumble dry low.";
export const CARE = CARE_NOTE;

export const PRODUCTS: ProductSeed[] = [
  // ------------------------------------------------------------ men
  { name: "Essential Crew Neck Tee", category: "men-t-shirts", garment: "tee", price: 1490, colors: ["Black", "White", "Navy", "Olive", "Grey"], sizes: MEN, material: COTTON, fit: "Regular fit", description: "The everyday tee: soft combed cotton, a clean crew neck and a shape that holds after every wash." },
  { name: "Relaxed Fit Graphic Tee", category: "men-t-shirts", garment: "tee-graphic", price: 1890, colors: ["White", "Black", "Sage"], sizes: MEN, material: COTTON, fit: "Relaxed fit", description: "Dropped shoulders and a roomy body with a small chest print inspired by Karachi's coastline.", isNew: true },
  { name: "Heavyweight Boxy Tee", category: "men-t-shirts", garment: "tee", price: 2290, colors: ["Charcoal", "Cream", "Rust"], sizes: MEN, material: "100% cotton, 240 GSM heavyweight", fit: "Boxy fit", description: "A thick, structured tee with a cropped boxy cut and a ribbed collar that keeps its shape.", isNew: true },
  { name: "Striped Pocket Tee", category: "men-t-shirts", garment: "tee-stripe", price: 1690, sale: 1190, colors: ["Navy", "Maroon"], sizes: MEN, material: COTTON, fit: "Regular fit", description: "Yarn-dyed stripes and a chest pocket for an easy weekend look." },
  { name: "Long Sleeve Waffle Tee", category: "men-t-shirts", garment: "tee-long", price: 2190, colors: ["Beige", "Charcoal", "Olive"], sizes: MEN, material: "Cotton waffle knit", fit: "Regular fit", description: "A textured waffle knit for cooler evenings, layered or on its own." },
  { name: "Pique Cotton Polo", category: "men-polos", garment: "polo", price: 2490, colors: ["Navy", "White", "Black", "Maroon", "Sky Blue"], sizes: MEN, material: "100% cotton pique", fit: "Regular fit", description: "A classic two-button polo in breathable pique with a ribbed collar and cuffs." },
  { name: "Textured Knit Polo", category: "men-polos", garment: "polo", price: 3290, colors: ["Cream", "Olive", "Charcoal"], sizes: MEN, material: "Cotton blend knit", fit: "Slim fit", description: "A fine-knit polo with a soft hand feel, smart enough for dinner.", isNew: true },
  { name: "Tipped Sports Polo", category: "men-polos", garment: "polo", price: 2290, sale: 1590, colors: ["White", "Navy"], sizes: MEN, material: "Polyester-cotton pique", fit: "Regular fit", description: "Contrast tipping on the collar and cuffs with a moisture-wicking finish." },
  { name: "Oxford Button-Down Shirt", category: "men-shirts", garment: "shirt", price: 3490, colors: ["White", "Sky Blue", "Navy"], sizes: MEN, material: "100% cotton oxford", fit: "Regular fit", description: "Our go-to oxford with a button-down collar, chest pocket and curved hem." },
  { name: "Linen Blend Shirt", category: "men-shirts", garment: "shirt", price: 3990, colors: ["Beige", "White", "Sage"], sizes: MEN, material: "55% linen, 45% cotton", fit: "Relaxed fit", description: "Light and airy linen blend made for Lahore summers.", isNew: true },
  { name: "Flannel Check Overshirt", category: "men-shirts", garment: "shirt-check", price: 4290, colors: ["Maroon", "Olive"], sizes: MEN, material: "Brushed cotton flannel", fit: "Relaxed fit", description: "A soft brushed flannel that works as a shirt or a light jacket." },
  { name: "Classic Pullover Hoodie", category: "men-hoodies", garment: "hoodie", price: 3990, colors: ["Black", "Grey", "Navy", "Olive"], sizes: MEN, material: "80% cotton, 20% polyester fleece", fit: "Regular fit", description: "Brushed fleece inside, a lined hood and a kangaroo pocket." },
  { name: "Zip-Through Hoodie", category: "men-hoodies", garment: "hoodie-zip", price: 4490, colors: ["Charcoal", "Black"], sizes: MEN, material: "Cotton-poly fleece", fit: "Regular fit", description: "A full-zip hoodie with metal zip pulls and side pockets." },
  { name: "Crew Neck Sweatshirt", category: "men-hoodies", garment: "sweatshirt", price: 3490, sale: 2490, colors: ["Grey", "Navy", "Beige"], sizes: MEN, material: "Loopback cotton terry", fit: "Regular fit", description: "A clean crew sweatshirt in loopback terry with ribbed trims." },
  { name: "Puffer Jacket", category: "men-jackets", garment: "jacket-puffer", price: 8990, colors: ["Black", "Olive", "Navy"], sizes: MEN, material: "Nylon shell, polyester fill", fit: "Regular fit", description: "Warm, light and packable with a high collar for winter mornings.", isNew: true },
  { name: "Denim Trucker Jacket", category: "men-jackets", garment: "jacket", price: 6490, colors: ["Light Wash", "Dark Wash"], sizes: MEN, material: "100% cotton denim, 12 oz", fit: "Regular fit", description: "The timeless trucker with chest flap pockets and adjustable waist tabs." },
  { name: "Bomber Jacket", category: "men-jackets", garment: "jacket", price: 6990, colors: ["Black", "Olive"], sizes: MEN, material: "Polyester twill, quilted lining", fit: "Regular fit", description: "Ribbed collar, cuffs and hem with a sleeve utility pocket." },
  { name: "Slim Fit Stretch Jeans", category: "men-jeans", garment: "jeans", price: 4490, colors: ["Dark Wash", "Light Wash", "Black"], sizes: WAIST, material: "98% cotton, 2% elastane denim", fit: "Slim fit", description: "A slim leg with just enough stretch to move all day." },
  { name: "Straight Fit Jeans", category: "men-jeans", garment: "jeans", price: 4290, colors: ["Dark Wash", "Light Wash"], sizes: WAIST, material: "100% cotton rigid denim", fit: "Straight fit", description: "Rigid denim that softens and fades with you." },
  { name: "Relaxed Carpenter Jeans", category: "men-jeans", garment: "jeans", price: 4990, colors: ["Light Wash"], sizes: WAIST, material: "100% cotton denim", fit: "Relaxed fit", description: "A wide relaxed leg with a hammer loop and utility pocket.", isNew: true },
  { name: "Chino Trousers", category: "men-trousers", garment: "trousers", price: 3990, colors: ["Khaki", "Navy", "Olive", "Black"], sizes: WAIST, material: "98% cotton twill, 2% elastane", fit: "Slim fit", description: "Smart-casual chinos with a hint of stretch." },
  { name: "Cargo Trousers", category: "men-trousers", garment: "cargo", price: 4490, colors: ["Olive", "Black", "Beige"], sizes: WAIST, material: "Cotton ripstop", fit: "Relaxed fit", description: "Six pockets, a relaxed leg and adjustable hems." },
  { name: "Fleece Joggers", category: "men-trousers", garment: "joggers", price: 2990, sale: 2190, colors: ["Grey", "Black", "Navy"], sizes: MEN, material: "Cotton-poly fleece", fit: "Tapered fit", description: "Elastic waist with drawcord, zip pockets and ribbed cuffs." },
  { name: "Chino Shorts", category: "men-shorts", garment: "shorts", price: 2490, colors: ["Khaki", "Navy", "Olive"], sizes: WAIST, material: "Cotton twill", fit: "Regular fit", description: "A 7-inch inseam chino short for warm days." },
  { name: "Terry Lounge Shorts", category: "men-shorts", garment: "shorts", price: 1990, colors: ["Grey", "Black"], sizes: MEN, material: "Cotton terry", fit: "Regular fit", description: "Soft terry shorts with a drawcord waist." },

  // ------------------------------------------------------------ women
  { name: "Ribbed Square Neck Top", category: "women-tops", garment: "top", price: 1990, colors: ["Black", "White", "Blush", "Sage"], sizes: ADULT, material: "Cotton-modal rib", fit: "Fitted", description: "A soft ribbed top with a flattering square neckline.", isNew: true },
  { name: "Puff Sleeve Blouse", category: "women-tops", garment: "blouse", price: 2990, colors: ["White", "Lilac", "Cream"], sizes: ADULT, material: "100% viscose", fit: "Regular fit", description: "Gentle puff sleeves and a relaxed body in fluid viscose." },
  { name: "Knit Tank Top", category: "women-tops", garment: "tank", price: 1690, sale: 1190, colors: ["Cream", "Black", "Mustard"], sizes: ADULT, material: "Cotton blend knit", fit: "Fitted", description: "A fine-knit tank that layers under everything." },
  { name: "Wrap Front Top", category: "women-tops", garment: "blouse", price: 2690, colors: ["Maroon", "Navy", "Teal"], sizes: ADULT, material: "Crepe", fit: "Regular fit", description: "A wrap-effect front with a tie at the waist." },
  { name: "Everyday Fitted Tee", category: "women-t-shirts", garment: "tee", price: 1390, colors: ["White", "Black", "Grey", "Blush"], sizes: ADULT, material: COTTON, fit: "Fitted", description: "A soft fitted tee with a slightly scooped crew neck." },
  { name: "Oversized Graphic Tee", category: "women-t-shirts", garment: "tee-graphic", price: 1890, colors: ["White", "Lilac", "Sage"], sizes: ADULT, material: COTTON, fit: "Oversized fit", description: "A roomy tee with a hand-drawn floral print.", isNew: true },
  { name: "Cropped Boxy Tee", category: "women-t-shirts", garment: "tee", price: 1590, colors: ["Cream", "Black", "Rust"], sizes: ADULT, material: COTTON, fit: "Cropped fit", description: "A cropped boxy cut that pairs with high-rise bottoms." },
  { name: "Tiered Midi Dress", category: "women-dresses", garment: "dress", price: 4990, colors: ["Sage", "Black", "Rust"], sizes: ADULT, material: "100% cotton voile", fit: "Relaxed fit", description: "A breezy tiered midi with a smocked back.", isNew: true },
  { name: "Shirt Dress", category: "women-dresses", garment: "dress-shirt", price: 4490, colors: ["Sky Blue", "White", "Khaki"], sizes: ADULT, material: "Cotton poplin", fit: "Regular fit", description: "A button-through shirt dress with a removable belt." },
  { name: "Ribbed Bodycon Dress", category: "women-dresses", garment: "dress", price: 3490, sale: 2490, colors: ["Black", "Maroon"], sizes: ADULT, material: "Viscose-elastane rib", fit: "Fitted", description: "A body-skimming rib midi for evenings out." },
  { name: "Floral Wrap Dress", category: "women-dresses", garment: "dress", price: 5290, colors: ["Navy", "Blush"], sizes: ADULT, material: "Printed viscose", fit: "Regular fit", description: "A wrap dress with fluttered sleeves in a soft floral print." },
  { name: "Oversized Poplin Shirt", category: "women-shirts", garment: "shirt", price: 3290, colors: ["White", "Sky Blue", "Lilac"], sizes: ADULT, material: "100% cotton poplin", fit: "Oversized fit", description: "A crisp oversized shirt to wear open, tucked or knotted." },
  { name: "Satin Camp Shirt", category: "women-shirts", garment: "shirt", price: 3790, colors: ["Cream", "Teal", "Black"], sizes: ADULT, material: "Satin-finish polyester", fit: "Relaxed fit", description: "A fluid satin shirt with a camp collar." },
  { name: "Cropped Hoodie", category: "women-hoodies", garment: "hoodie", price: 3690, colors: ["Grey", "Lilac", "Black", "Sage"], sizes: ADULT, material: "Cotton-poly fleece", fit: "Cropped fit", description: "A cropped fleece hoodie with a drawcord hood.", isNew: true },
  { name: "Oversized Sweatshirt", category: "women-hoodies", garment: "sweatshirt", price: 3290, sale: 2290, colors: ["Cream", "Grey", "Blush"], sizes: ADULT, material: "Loopback terry", fit: "Oversized fit", description: "A cosy oversized crew with dropped shoulders." },
  { name: "Quarter-Zip Pullover", category: "women-hoodies", garment: "sweatshirt", price: 3990, colors: ["Navy", "Beige"], sizes: ADULT, material: "Brushed fleece", fit: "Regular fit", description: "A half-zip funnel neck in brushed fleece." },
  { name: "High-Rise Mom Jeans", category: "women-jeans", garment: "jeans", price: 4290, colors: ["Light Wash", "Dark Wash"], sizes: W_WAIST, material: "100% cotton denim", fit: "Mom fit", description: "A high rise and a relaxed tapered leg." },
  { name: "Wide Leg Jeans", category: "women-jeans", garment: "jeans-wide", price: 4690, colors: ["Light Wash", "Black"], sizes: W_WAIST, material: "Cotton denim", fit: "Wide leg", description: "A full-length wide leg with a high waist.", isNew: true },
  { name: "Skinny Stretch Jeans", category: "women-jeans", garment: "jeans", price: 3990, sale: 2790, colors: ["Dark Wash", "Black"], sizes: W_WAIST, material: "Cotton-elastane denim", fit: "Skinny fit", description: "A sculpting skinny jean with all-day stretch." },
  { name: "Wide Leg Trousers", category: "women-trousers", garment: "trousers-wide", price: 3790, colors: ["Black", "Beige", "Olive"], sizes: ADULT, material: "Crepe", fit: "Wide leg", description: "Fluid wide-leg trousers with a comfortable elastic back." },
  { name: "Straight Fit Chinos", category: "women-trousers", garment: "trousers", price: 3490, colors: ["Khaki", "Black"], sizes: W_WAIST, material: "Cotton twill", fit: "Straight fit", description: "Easy straight chinos with a mid rise." },
  { name: "Pleated Midi Skirt", category: "women-skirts", garment: "skirt", price: 3290, colors: ["Black", "Sage", "Mustard"], sizes: ADULT, material: "Satin-finish polyester", fit: "A-line", description: "A swishy pleated midi with an elastic waist." },
  { name: "Denim Mini Skirt", category: "women-skirts", garment: "skirt-mini", price: 2790, colors: ["Light Wash", "Black"], sizes: W_WAIST, material: "Cotton denim", fit: "A-line", description: "A classic five-pocket denim mini." },

  // ------------------------------------------------------------ kids
  { name: "Kids Dino Print Tee", category: "kids-t-shirts", garment: "tee-graphic", price: 990, colors: ["Sky Blue", "Mustard", "White"], sizes: KIDS, material: "100% cotton", fit: "Regular fit", description: "A soft tee with a friendly dinosaur print." },
  { name: "Kids Striped Tee", category: "kids-t-shirts", garment: "tee-stripe", price: 890, colors: ["Navy", "Red"], sizes: KIDS, material: "100% cotton", fit: "Regular fit", description: "Bright stripes for playground days." },
  { name: "Kids Basic Tee 2-Pack", category: "kids-t-shirts", garment: "tee", price: 1490, sale: 1090, colors: ["White", "Grey"], sizes: KIDS, material: "100% cotton", fit: "Regular fit", description: "Two everyday tees in one pack." },
  { name: "Kids Zip Hoodie", category: "kids-hoodies", garment: "hoodie-zip", price: 2290, colors: ["Navy", "Red", "Grey"], sizes: KIDS, material: "Cotton-poly fleece", fit: "Regular fit", description: "A cosy zip hoodie with easy-grip pulls." },
  { name: "Kids Bear Ear Hoodie", category: "kids-hoodies", garment: "hoodie", price: 2490, colors: ["Brown", "Beige"], sizes: KIDS, material: "Sherpa-lined fleece", fit: "Regular fit", description: "A sherpa-lined hoodie with little bear ears.", isNew: true },
  { name: "Kids Pull-On Jeans", category: "kids-bottoms", garment: "jeans", price: 1990, colors: ["Dark Wash", "Light Wash"], sizes: KIDS, material: "Stretch denim", fit: "Regular fit", description: "Pull-on jeans with an elastic waist and adjustable tabs." },
  { name: "Kids Cargo Shorts", category: "kids-bottoms", garment: "shorts", price: 1490, colors: ["Khaki", "Olive"], sizes: KIDS, material: "Cotton twill", fit: "Regular fit", description: "Pocket-packed shorts for adventures." },

  // ------------------------------------------------------------ juniors
  { name: "Juniors Varsity Tee", category: "juniors-t-shirts", garment: "tee-graphic", price: 1290, colors: ["White", "Navy", "Maroon"], sizes: JUNIOR, material: "100% cotton", fit: "Regular fit", description: "A varsity-print tee for school and weekends." },
  { name: "Juniors Essential Tee", category: "juniors-t-shirts", garment: "tee", price: 1090, colors: ["Black", "Grey", "Olive"], sizes: JUNIOR, material: "100% cotton", fit: "Regular fit", description: "An everyday crew tee in soft cotton." },
  { name: "Juniors Logo Hoodie", category: "juniors-hoodies", garment: "hoodie", price: 2990, colors: ["Black", "Grey", "Sage"], sizes: JUNIOR, material: "Cotton-poly fleece", fit: "Regular fit", description: "A fleece hoodie with a small embroidered logo.", isNew: true },
  { name: "Juniors Colour Block Hoodie", category: "juniors-hoodies", garment: "hoodie", price: 3190, sale: 2390, colors: ["Navy", "Teal"], sizes: JUNIOR, material: "Cotton-poly fleece", fit: "Regular fit", description: "A two-tone hoodie with a front pocket." },
  { name: "Juniors Track Joggers", category: "juniors-joggers", garment: "joggers", price: 2190, colors: ["Black", "Navy", "Grey"], sizes: JUNIOR, material: "Polyester tricot", fit: "Tapered fit", description: "Track joggers with side stripes and zip pockets." },

  // ------------------------------------------------------------ accessories
  { name: "Classic Baseball Cap", category: "accessories-caps", garment: "cap", price: 1290, colors: ["Black", "Navy", "Beige", "Olive"], sizes: ONE, material: "Cotton twill", description: "A six-panel cap with an adjustable strap.", finalSale: true },
  { name: "Corduroy Cap", category: "accessories-caps", garment: "cap", price: 1490, colors: ["Brown", "Cream"], sizes: ONE, material: "Cotton corduroy", description: "A soft corduroy cap with a curved brim.", isNew: true, finalSale: true },
  { name: "Canvas Tote Bag", category: "accessories-bags", garment: "tote", price: 1490, colors: ["Cream", "Black"], sizes: ONE, material: "12 oz cotton canvas", description: "A sturdy tote with an inside zip pocket." },
  { name: "Everyday Backpack", category: "accessories-bags", garment: "backpack", price: 4990, colors: ["Black", "Olive", "Navy"], sizes: ONE, material: "Water-resistant polyester", description: "A 20L backpack with a padded laptop sleeve." },
  { name: "Crossbody Sling Bag", category: "accessories-bags", garment: "sling", price: 2490, sale: 1790, colors: ["Black", "Charcoal"], sizes: ONE, material: "Nylon", description: "A compact sling for phone, wallet and keys." },
  { name: "Crew Socks 3-Pack", category: "accessories-socks", garment: "socks", price: 890, colors: ["White", "Black", "Grey"], sizes: SOCKS, material: "Cotton blend", description: "Cushioned crew socks, three pairs.", finalSale: true },
  { name: "Ankle Socks 5-Pack", category: "accessories-socks", garment: "socks", price: 1190, colors: ["White", "Black"], sizes: SOCKS, material: "Cotton blend", description: "Low-cut socks, five pairs.", finalSale: true },
  { name: "Leather Belt", category: "accessories-belts", garment: "belt", price: 2490, colors: ["Brown", "Black"], sizes: BELT, material: "Genuine leather", description: "A full-grain leather belt with a brushed metal buckle." },
  { name: "Canvas Web Belt", category: "accessories-belts", garment: "belt", price: 1290, colors: ["Navy", "Olive", "Black"], sizes: BELT, material: "Cotton webbing", description: "A casual web belt with a slide buckle." },
];
