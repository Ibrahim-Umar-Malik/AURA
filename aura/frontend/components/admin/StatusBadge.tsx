export default function StatusBadge({ status }: { status: string }) {
  const color = status === "Delivered" ? "bg-green-100 text-green-700" : status === "Cancelled" ? "bg-red-100 text-red-700"
    : status === "Return Requested" ? "bg-purple-100 text-purple-700" : status === "Pending" ? "bg-amber-100 text-amber-700" : "bg-blue-100 text-blue-700";
  return <span className={`text-xs font-medium px-2 py-1 rounded-full whitespace-nowrap ${color}`}>{status}</span>;
}
