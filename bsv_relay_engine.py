<!-- 既存コントロール群に追加 -->
<button class="primary" onclick="runFullSwarmDemo()">Launch Full Swarm Demo (Settle -> Slash -> Relay)</button>
<button class="ghost" onclick="generateGenesisKey()">Generate New BSV Keypair</button>
<button class="ghost" onclick="scanUnspentUtxos()">Scan Unspent UTXOs</button>

<script>
async function generateGenesisKey() {
  const net = document.getElementById("netSelect")?.value || "mainnet";
  const res = await fetch("/api/v1/wallet/generate", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ network: net })
  });
  const data = await res.json();
  if (!data.ok) return alert(data.error || "Key generation failed");
  if (document.getElementById("wifInput")) document.getElementById("wifInput").value = data.wif;
  if (document.getElementById("changeAddrInput")) document.getElementById("changeAddrInput").value = data.address;
  if (document.getElementById("ownerAddrInput")) document.getElementById("ownerAddrInput").value = data.address;
  const inspector = document.querySelector("pre, code, #inspector") || null;
  if (inspector) inspector.textContent = JSON.stringify(data, null, 2);
  alert("鍵ペアを発行したよ！\nAddress: " + data.address + "\nここに少額BSVを送金してから Scan Unspent UTXOs を押そう。");
}

async function scanUnspentUtxos() {
  const net = document.getElementById("netSelect")?.value || "mainnet";
  const addr = document.getElementById("ownerAddrInput")?.value || document.getElementById("changeAddrInput")?.value;
  if (!addr) return alert("BSV Address を先に入れてね");
  const res = await fetch(`/api/v1/utxos/${encodeURIComponent(addr)}?network=${encodeURIComponent(net)}`);
  const data = await res.json();
  if (data.ok && data.utxos.length > 0) {
    const u = data.utxos[0];
    if (document.getElementById("srcTxidInput")) document.getElementById("srcTxidInput").value = u.txid;
    if (document.getElementById("voutInput")) document.getElementById("voutInput").value = u.vout;
    if (document.getElementById("satsInput")) document.getElementById("satsInput").value = u.satoshis;
    alert(`未spent UTXO を発見！\nTXID: ${u.txid}\nVout: ${u.vout}\nSatoshis: ${u.satoshis}`);
  } else {
    alert("未spent UTXO がまだ見つからないか、取得エラーだよ。着金後に再スキャンしてみて。");
  }
}

async function runFullSwarmDemo() {
  // 1. 正常サブタスク決済
  if (typeof executeHonest === "function") await executeHonest();
  await new Promise(r => setTimeout(r, 900));
  // 2. 不正ワーカー検知＆スラッシング
  if (typeof simulateFraud === "function") await simulateFraud();
  await new Promise(r => setTimeout(r, 900));
  // 3. 残余UTXOバトンリレー継続（正規ワーカーへ再割り当て）
  if (typeof executeHonest === "function") await executeHonest();
}
</script>
