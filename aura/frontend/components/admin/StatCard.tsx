interface StatCardProps {
  title: string;
  value: string | number;
  subtitle?: string;
  change?: string;
  changePositive?: boolean;
  icon: React.ReactNode;
  iconBg: string;
  extra?: React.ReactNode;
}

export default function StatCard({
  title, value, subtitle, change, changePositive, icon, iconBg, extra,
}: StatCardProps) {
  return (
    <div className="bg-white rounded-xl p-5 flex flex-col gap-3 shadow-sm border border-gray-100">
      <div className="flex items-start justify-between">
        <div>
          <p className="text-sm text-gray-500 font-medium">{title}</p>
          <p className="text-3xl font-bold text-gray-900 mt-1">{value}</p>
          {subtitle && <p className="text-xs text-gray-400 mt-0.5">{subtitle}</p>}
          {change && (
            <p className={`text-xs mt-1 font-medium ${changePositive ? "text-green-600" : "text-red-500"}`}>
              {change}
            </p>
          )}
        </div>
        <div className={`w-12 h-12 rounded-xl flex items-center justify-center text-white flex-shrink-0`}
          style={{ background: iconBg }}>
          {icon}
        </div>
      </div>
      {extra}
    </div>
  );
}
