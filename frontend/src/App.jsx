import React, { useCallback, useEffect, useMemo, useState } from "react";

const STAGES = [
  { id: "囊眉首", hint: "卸净、灌仓、挂签" },
  { id: "宿页仓", hint: "宿主机页池" },
  { id: "客机囊签", hint: "客机气囊名册" },
  { id: "水位钉板", hint: "目标水位" },
  { id: "胀缩鼓", hint: "胀缩令下发" },
  { id: "归还笺廊", hint: "客机归还页" },
  { id: "可分账", hint: "宿侧可分回写" },
  { id: "囊衡核", hint: "四位同票核对" },
];

async function api(path, opts) {
  const r = await fetch(`/api${path}`, {
    headers: { "Content-Type": "application/json" },
    ...opts,
  });
  return r.json();
}

function say(path, r) {
  if (!r) return { text: "无应答", bad: true };
  if (r.ok === false && r.err) return { text: r.err, bad: true };
  if (path === "/囊面卸净") return { text: `囊面已卸净 · 世代 ${r.囊面世代 ?? "—"}` };
  if (path === "/灌入宿页") return { text: r.msg || `宿页仓 ${r.仓号} · 空闲 ${r.空闲页}` };
  if (path === "/挂客机囊签") return { text: r.msg || `已挂囊签 ${r.挂入 ?? ""}`.trim() };
  if (path === "/钉目标水位") return { text: `水位钉 ${r.钉号} · 目标 ${r.目标页} 页` };
  if (path === "/下发胀令") return { text: `胀令 ${r.令号} · 归还 ${r.页数} 页` };
  if (path === "/宿侧可分回写") {
    const pass = r.囊衡核?.通过;
    return {
      text: `回写 ${r.已回写} 页 · 空闲 ${r.空闲页} · ${pass ? "囊衡核通过" : "囊衡核未齐"}`,
      bad: !pass,
    };
  }
  if (path === "/零一主链") {
    const pass = r.囊衡核?.通过;
    return {
      text: pass ? `主链跑通 · 签 ${r.囊衡核?.签号 || ""}` : (r.err || "主链未齐"),
      bad: !pass,
    };
  }
  return { text: "已完成", bad: false };
}

function Sheet({ rows, cols }) {
  if (!rows?.length) return <p className="empty">这一站还没有行</p>;
  return (
    <div className="sheet">
      <table>
        <thead>
          <tr>{cols.map((c) => <th key={c}>{c}</th>)}</tr>
        </thead>
        <tbody>
          {rows.map((row, i) => (
            <tr key={i}>{cols.map((c) => <td key={c}>{String(row[c] ?? "")}</td>)}</tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export default function App() {
  const [stage, setStage] = useState("囊眉首");
  const [data, setData] = useState(null);
  const [flash, setFlash] = useState({ text: "", bad: false });

  const load = useCallback(async () => {
    const d = await api("/总览");
    setData(d);
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const act = async (path, body) => {
    const r = await api(path, {
      method: "POST",
      body: body ? JSON.stringify(body) : undefined,
    });
    setFlash(say(path, r));
    await load();
  };

  const 核 = data?.囊衡核;
  const stageMeta = STAGES.find((s) => s.id === stage);

  let ops = <p className="hint">本站以表格为主；操作在囊眉首或对应工位。</p>;
  if (stage === "囊眉首") {
    ops = (
      <div className="ops">
        <button className="primary" onClick={() => act("/囊面卸净")}>囊面卸净</button>
        <button onClick={() => act("/灌入宿页")}>灌入宿页</button>
        <button onClick={() => act("/挂客机囊签")}>挂客机囊签</button>
        <button onClick={() => act("/零一主链")}>一键主链</button>
      </div>
    );
  } else if (stage === "水位钉板") {
    ops = (
      <div className="ops">
        <button className="primary" onClick={() => act("/钉目标水位", { 目标页: 512 })}>钉目标水位</button>
      </div>
    );
  } else if (stage === "胀缩鼓") {
    ops = (
      <div className="ops">
        <button className="primary" onClick={() => act("/下发胀令")}>下发胀令</button>
      </div>
    );
  } else if (stage === "可分账") {
    ops = (
      <div className="ops">
        <button className="primary" onClick={() => act("/宿侧可分回写")}>宿侧可分回写</button>
      </div>
    );
  }

  const panel = useMemo(() => {
    if (!data) return <p className="empty">加载中…</p>;
    if (stage === "囊眉首") {
      return (
        <div className="meters">
          <div className="meter"><span>宿页仓</span><strong>{data.宿页?.length ?? 0}</strong></div>
          <div className="meter"><span>囊签</span><strong>{data.囊签?.length ?? 0}</strong></div>
          <div className="meter"><span>胀令</span><strong>{data.胀缩?.length ?? 0}</strong></div>
          <div className={`meter ${核?.通过 ? "ok" : "no"}`}><span>囊衡核</span><strong>{核?.通过 ? "通过" : "未齐"}</strong></div>
        </div>
      );
    }
    if (stage === "宿页仓") return <Sheet rows={data.宿页} cols={["仓号", "总页", "空闲页", "态"]} />;
    if (stage === "客机囊签") return <Sheet rows={data.囊签} cols={["签号", "机号", "名文", "现囊页", "态"]} />;
    if (stage === "水位钉板") return <Sheet rows={data.水位} cols={["钉号", "签号", "目标页", "态"]} />;
    if (stage === "胀缩鼓") return <Sheet rows={data.胀缩} cols={["令号", "签号", "方向", "页数", "态"]} />;
    if (stage === "归还笺廊") return <Sheet rows={data.归还} cols={["笺号", "令号", "页数", "态"]} />;
    if (stage === "可分账") return <Sheet rows={data.可分} cols={["账号", "签号", "可分页", "已回写", "态"]} />;
    if (stage === "囊衡核") {
      return (
        <div className="meters">
          <div className={`meter ${核?.水位已钉 ? "ok" : "no"}`}><span>水位已钉</span><strong>{核?.水位已钉 ? "是" : "否"}</strong></div>
          <div className={`meter ${核?.胀令已成 ? "ok" : "no"}`}><span>胀令已成</span><strong>{核?.胀令已成 ? "是" : "否"}</strong></div>
          <div className={`meter ${核?.归还已入 ? "ok" : "no"}`}><span>归还已入</span><strong>{核?.归还已入 ? "是" : "否"}</strong></div>
          <div className={`meter ${核?.可分已回写 ? "ok" : "no"}`}><span>可分已回写</span><strong>{核?.可分已回写 ? "是" : "否"}</strong></div>
          <div className={`meter ${核?.通过 ? "ok" : "no"}`}><span>核对</span><strong>{核?.通过 ? "通过" : (核?.原因 || "未齐")}</strong></div>
        </div>
      );
    }
    return null;
  }, [data, stage, 核]);

  return (
    <div className="app">
      <header className="brand">
        <h1>气囊</h1>
        <p>目标水位钉 → 气囊胀缩 → 客机页归还 → 宿主机可分回写 → 气囊账与可用页对拍</p>
      </header>
      <nav className="word-nav">
        {STAGES.map((s) => (
          <button key={s.id} className={stage === s.id ? "on" : ""} onClick={() => setStage(s.id)}>
            {s.id}
          </button>
        ))}
      </nav>
      <div className="main">
        <aside className="ops-col">
          <h2>{stage}</h2>
          <p className="hint">{stageMeta?.hint}</p>
          {ops}
          {flash.text ? <div className={`flash ${flash.bad ? "bad" : ""}`}>{flash.text}</div> : null}
        </aside>
        <section className="sheet-col">{panel}</section>
      </div>
    </div>
  );
}
