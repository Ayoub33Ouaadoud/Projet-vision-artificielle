import { Bar, BarChart, CartesianGrid, Cell, Pie, PieChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';

const COLORS = ['#28b6a7', '#7899ff', '#e8a257', '#eb7180', '#a77ae8'];

export function CategoryChart({ data }: { data: Array<{ name: string; count: number }> }) {
  return <ResponsiveContainer width="100%" height={240}>
    <BarChart data={data} margin={{ top: 18, right: 12, left: -18, bottom: 0 }}>
      <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#edf0f3" />
      <XAxis dataKey="name" axisLine={false} tickLine={false} tick={{ fill: '#7c8793', fontSize: 12 }} />
      <YAxis allowDecimals={false} axisLine={false} tickLine={false} tick={{ fill: '#9aa4af', fontSize: 11 }} />
      <Tooltip />
      <Bar dataKey="count" name="Dommages" radius={[6, 6, 0, 0]}>
        {data.map((_, index) => <Cell key={index} fill={COLORS[index % COLORS.length]} />)}
      </Bar>
    </BarChart>
  </ResponsiveContainer>;
}

export function SeverityChart({ data }: { data: Array<{ name: string; value: number }> }) {
  return <div className="pie-wrap">
    <ResponsiveContainer width="58%" height={210}>
      <PieChart>
        <Pie data={data} dataKey="value" nameKey="name" innerRadius={54} outerRadius={78} paddingAngle={4}>
          {data.map((_, index) => <Cell key={index} fill={COLORS[index % COLORS.length]} />)}
        </Pie>
        <Tooltip />
      </PieChart>
    </ResponsiveContainer>
    <div className="legend-list">{data.map((item, index) => <div key={item.name}><i style={{ background: COLORS[index % COLORS.length] }} /><span>{item.name}</span><b>{item.value}</b></div>)}</div>
  </div>;
}
