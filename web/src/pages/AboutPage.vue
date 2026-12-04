<script setup lang="ts">
// 關於：寫給來看作品集的人（不一定懂統計）。為什麼做、學到什麼、怎麼看穿別人的玩法、這不是選號工具、
// 資料來源、技術架構（簡單的方塊圖）、限制與免責。
// 不寫家裡設備的細節（連接埠、主機名稱、帳號、mini 上的其他服務、網路狀況），只說「家裡一台 Mac mini」。
// 數字（開獎期數、報表份數、主題數）執行時從 /api/draws 的 total 和 /api/reports 取；取不到就寫約略值或不顯示。
import { computed } from 'vue'
import { RouterLink } from 'vue-router'
import { api } from '../api'
import { useAsync } from '../composables/useAsync'
import { num } from '../format'
import Disclaimer from '../components/Disclaimer.vue'
import { parseSlug } from '../components/report/reportCatalog'

const drawCount = useAsync(async () => (await api.draws({ limit: 1 })).total)
const reports = useAsync(() => api.reports())
const reportCount = computed(() => reports.data.value?.length ?? null)
const topicCount = computed(() => {
  const list = reports.data.value
  return list ? new Set(list.map((r) => parseSlug(r.slug).strategy)).size : null
})

const CONCEPTS = [
  { name: '往前驗證', en: 'walk-forward', text: '每一期只用「當時已經知道」的資料去猜，再拿真正開出的號碼打分數。不能偷看答案。' },
  { name: '校準', en: 'calibration', text: '模型說某個號碼有 20% 會開，實際上是不是真的有兩成開出？說得出機率，不代表機率是對的。' },
  { name: '過度擬合', en: 'overfitting', text: '在舊資料裡一定挑得出「很準」的規則，換到沒看過的期數就失靈。準過，不代表有本事。' },
  { name: '多重比較', en: 'multiple testing', text: '一次比十幾種方法，總有一個看起來特別好。從很多個裡挑出來的第一名，多半只是運氣。' },
]

const PLAYS = [
  { name: '熱號、冷號', text: '「最近常開的會繼續開」「很久沒開的快開了」。回測下來，兩種都和電腦隨機選號差不多。' },
  { name: '看路', text: '把開獎排成像百家樂那樣的路單。畫得再漂亮，下一期開哪一邊的機率還是一半。' },
  { name: '包牌', text: '「中 4 保 3」保證的是：條件成立時至少拿回多少。要問的是，那個條件本身多久才成立一次。' },
  { name: '機器學習「預測」', text: '模型一定會算出一組機率，看起來很科學。要問的是：它在沒看過的期數上，有沒有贏過隨便亂猜？' },
]

const LAYERS = [
  {
    where: '家裡一台 Mac mini',
    name: 'Postgres ＋ Python',
    does: '抓開獎資料、跑回測、算報表',
    why: '計算都是批次工作，在本機跑就好；用 SQL 自由探索，資料完整留在自己手上。',
  },
  {
    where: 'Cloudflare',
    name: 'D1 資料庫',
    does: '網站用的唯讀副本',
    why: '網站不依賴家裡那台機器：它關機或斷線時，網站照常運作，資料停在最後一次同步。',
  },
  {
    where: 'Cloudflare',
    name: 'Pages Functions（Hono）',
    does: '只讀的 API',
    why: '程式很少，和前端用同一套 TypeScript 型別，一起部署。',
  },
  {
    where: '瀏覽器',
    name: 'Vue ＋ ECharts',
    does: '你現在看到的網站',
    why: '一頁有很多張圖，切換彩種或參數時圖表一起更新；深淺色、手機都能看。',
  },
]
const HOPS = ['同步、發布', '查詢', 'JSON']
</script>

<template>
  <div class="about">
    <header class="page-head">
      <div class="head-text">
        <h1>關於 Labs-Lotto</h1>
        <p class="notice">開獎為隨機，統計不能預測中獎。這是一個拿彩券資料練統計和資料工程的個人作品，不是選號工具。</p>
      </div>
    </header>

    <section class="lead-block" aria-label="這個網站在做什麼">
      <p class="lead">
        這裡收集台灣威力彩、大樂透每一期的開獎結果，用來練習統計、畫圖和資料工程：資料怎麼抓、怎麼驗證一個方法到底有沒有用、怎麼把結果做成看得懂的圖。
      </p>
      <dl class="figures">
        <div>
          <dt>開獎期數（兩個彩種合計）</dt>
          <dd class="figure">{{ drawCount.data.value ? num(drawCount.data.value) : '約 4,000' }}</dd>
        </div>
        <div v-if="reportCount">
          <dt>公開報表</dt>
          <dd class="figure">{{ num(reportCount) }}</dd>
        </div>
        <div v-if="topicCount">
          <dt>主題與方法</dt>
          <dd class="figure">{{ num(topicCount) }}</dd>
        </div>
      </dl>
    </section>

    <section class="block" aria-labelledby="why">
      <header class="section-head"><h2 id="why"><span class="no num">01</span>為什麼做</h2></header>
      <div class="prose">
        <p>想練統計，最麻煩的是不知道答案對不對。彩券剛好相反：每個號碼開出的真實機率都能精確算出來，任何方法準不準，都可以對答案。</p>
        <ul>
          <li><strong>答案已知</strong>：威力彩第一區每個號碼每期都是 6/38，不管過去開了什麼。</li>
          <li><strong>資料乾淨、免費</strong>：開獎結果公開，十幾年下來有四千多期，每期還有銷售額和各獎項的獎金。</li>
          <li><strong>犯錯不花錢</strong>：模型自己騙自己、統計用錯，在這裡都看得到後果，但不會真的賠錢。</li>
        </ul>
      </div>
    </section>

    <section class="block" aria-labelledby="learned">
      <header class="section-head"><h2 id="learned"><span class="no num">02</span>學到什麼</h2></header>
      <p class="prose">做這個網站時一直在用的四個觀念。報表裡每一張圖都會把方法的成績和「理論值」「電腦隨機選號」放在一起比。</p>
      <ul class="cards">
        <li v-for="c in CONCEPTS" :key="c.name" class="sheet card">
          <h3>{{ c.name }} <span class="en">{{ c.en }}</span></h3>
          <p>{{ c.text }}</p>
        </li>
      </ul>
      <p class="more"><RouterLink to="/learn">學習地圖：21 課，每一課連到示範它的報表和那一張圖</RouterLink></p>
    </section>

    <section class="block" aria-labelledby="plays">
      <header class="section-head"><h2 id="plays"><span class="no num">03</span>看懂別人的玩法</h2></header>
      <p class="prose">市面上很多「選號技巧」包裝得很像研究。自己把它們做一遍、和隨機比一次，下次看到「準確率九成」的廣告，就知道該問什麼，不容易被吸進去。</p>
      <dl class="plays">
        <div v-for="p in PLAYS" :key="p.name">
          <dt>{{ p.name }}</dt>
          <dd>{{ p.text }}</dd>
        </div>
      </dl>
    </section>

    <section class="block" aria-labelledby="not-picker">
      <header class="section-head"><h2 id="not-picker"><span class="no num">04</span>這不是選號工具</h2></header>
      <div class="prose">
        <ul>
          <li>本站試過的方法，往前驗證的成績都和電腦隨機選號差不多，落在隨機的範圍裡。</li>
          <li>公開的是各方法的<strong>成績</strong>，不是號碼。方法對下一期算出的輸出只放在站主自己的研究區，不公開。</li>
          <li><RouterLink to="/sim">模擬選號</RouterLink>沒有真的購買彩券、沒有任何金流：每期的測試組合在開獎前產生並記錄時間，開獎後才公開對獎結果，用來和電腦隨機、理論期望對照。</li>
        </ul>
        <Disclaimer class="callout" />
      </div>
    </section>

    <section class="block" aria-labelledby="data">
      <header class="section-head"><h2 id="data"><span class="no num">05</span>資料來源與更新</h2></header>
      <div class="prose">
        <ul>
          <li>資料來源：台灣彩券股份有限公司公開的開獎查詢資料（號碼、開出順序、銷售額、各獎項中獎注數與獎金）。威力彩從 2008 年起，大樂透從 2007 年起。</li>
          <li>開獎結果請以台灣彩券官方公告為準；本站轉錄或計算若有出入，以官方為準。</li>
          <li>開獎日晚上自動抓新的一期，檢查號碼和獎項都合理之後才寫入，再同步到網站；報表用最新一期重做。</li>
          <li>台彩偶爾公布得比較晚，會在當晚稍後的排程補上。每一頁底部有資料更新時間。</li>
          <li>本站是個人作品，與台灣彩券沒有任何合作或隸屬關係，也不使用它的商標或標誌。</li>
        </ul>
      </div>
    </section>

    <section class="block" aria-labelledby="arch">
      <header class="section-head"><h2 id="arch"><span class="no num">06</span>技術架構</h2></header>
      <p class="prose">計算都在家裡，雲端只負責讀和顯示。報表發布之後就固定下來，網站不重算。</p>
      <ol class="arch" aria-label="資料從左到右（手機上由上到下）流動">
        <template v-for="(l, i) in LAYERS" :key="l.name">
          <li class="layer">
            <span class="where">{{ l.where }}</span>
            <strong class="name">{{ l.name }}</strong>
            <span class="does">{{ l.does }}</span>
            <span class="why">{{ l.why }}</span>
          </li>
          <li v-if="i < HOPS.length" class="hop" aria-hidden="true">
            <span class="hop-label">{{ HOPS[i] }}</span>
            <svg class="hop-arrow" viewBox="0 0 24 12" width="24" height="12"><path d="M0 6h21M16 1l5 5-5 5" fill="none" stroke="currentColor" stroke-width="1.5" /></svg>
          </li>
        </template>
      </ol>
      <p class="prose small muted">站主專區用 Cloudflare Access 登入，伺服器端檢查身分後才回資料，不是只在畫面上藏起來。</p>
    </section>

    <section class="block" aria-labelledby="limits">
      <header class="section-head"><h2 id="limits"><span class="no num">07</span>限制與免責</h2></header>
      <div class="prose">
        <ul>
          <li>統計只能描述過去。開獎每期重新開始，過去的任何規律都不會讓下一期比較容易中。</li>
          <li>回測用實際獎金算損益；頭獎、貳獎這類浮動獎項會和其他得主平分，金額是估計。</li>
          <li>報表每期重做，說明裡引用的個別數字可能和現在打開時略有不同。</li>
          <li>個人學習用的非商業網站：不收費、沒有廣告，不販售號碼或預測。</li>
          <li>不提供購買、代買、合買或任何投注服務，也沒有任何金流；「模擬選號」只是記錄各方法的輸出，用來和隨機對照。</li>
        </ul>
        <Disclaimer class="callout" />
      </div>
    </section>
  </div>
</template>

<style scoped>
.head-text { min-width: 0; flex: 1 1 28rem; }
.page-head .notice { margin-top: var(--space-xs); color: var(--c-ink-2); font-size: var(--text-base); max-width: 56ch; }

.lead-block { margin-top: var(--space-lg); }
.lead { max-width: 64ch; font-size: var(--text-lg); line-height: 1.65; color: var(--c-ink); }
.figures { display: flex; flex-wrap: wrap; gap: var(--space-md) var(--space-2xl); margin: var(--space-lg) 0 0; }
.figures > div { min-width: 0; }
.figures dt { font-size: var(--text-sm); color: var(--c-muted); }
.figures dd { margin: var(--space-2xs) 0 0; font-size: var(--text-2xl); }

.block { margin-top: var(--space-2xl); }
.no { margin-right: var(--space-sm); font-size: var(--text-base); color: var(--c-muted); vertical-align: 0.1em; }
.prose { max-width: 68ch; line-height: 1.75; color: var(--c-ink-2); }
.prose > * + * { margin-top: var(--space-sm); }
.prose ul { margin-block: 0; padding-left: 1.25em; }
.prose li + li { margin-top: var(--space-2xs); }
.prose strong { color: var(--c-ink); font-weight: 600; }
.callout { margin-top: var(--space-md); padding: var(--space-sm) var(--space-md); background: var(--c-paper-2); border-left: var(--rule-bar) solid var(--c-rule-2); }

.cards { list-style: none; margin: var(--space-md) 0 0; padding: 0; display: grid; grid-template-columns: repeat(auto-fill, minmax(min(100%, 15rem), 1fr)); gap: var(--space-md); }
.card h3 { font-size: var(--text-lg); }
.card .en { margin-left: var(--space-2xs); font: 400 var(--text-xs)/1 var(--font-body); color: var(--c-muted); }
.card p { margin-top: var(--space-xs); line-height: 1.65; color: var(--c-ink-2); }
.more { margin-top: var(--space-md); }
.more a { display: inline-flex; align-items: center; min-height: 36px; font-weight: 600; }

.plays { margin: var(--space-md) 0 0; max-width: 72ch; }
.plays > div { display: grid; grid-template-columns: 10rem 1fr; gap: var(--space-md); padding: var(--space-sm) 0; border-top: var(--rule-hair) solid var(--c-rule); }
.plays > div:last-child { border-bottom: var(--rule-hair) solid var(--c-rule); }
.plays dt { font: 600 var(--text-base)/1.5 var(--font-display); color: var(--c-ink); }
.plays dd { margin: 0; line-height: 1.7; color: var(--c-ink-2); }

/* 架構圖：桌面左到右一排（方塊、箭頭交錯），手機上到下 */
.arch { list-style: none; margin: var(--space-md) 0; padding: 0; display: grid; grid-template-columns: 1fr auto 1fr auto 1fr auto 1fr; align-items: stretch; }
.layer { display: flex; flex-direction: column; gap: var(--space-2xs); min-width: 0; padding: var(--space-sm) var(--space-md) var(--space-md); background: var(--c-sheet); border: var(--rule-hair) solid var(--c-rule); border-top: var(--rule-bar) solid var(--c-ink); }
.layer:first-child { border-top-color: var(--c-accent); }
.where { font-size: var(--text-xs); color: var(--c-muted); }
.name { font: 600 var(--text-base)/1.35 var(--font-display); color: var(--c-ink); }
.does { font-size: var(--text-sm); color: var(--c-ink-2); }
.why { margin-top: auto; padding-top: var(--space-xs); border-top: var(--rule-hair) solid var(--c-rule); font-size: var(--text-sm); line-height: 1.6; color: var(--c-muted); }
.hop { display: flex; flex-direction: column; align-items: center; justify-content: center; gap: var(--space-2xs); width: 5.5rem; padding: 0 var(--space-2xs); color: var(--c-muted); text-align: center; }
.hop-label { font-size: var(--text-xs); line-height: 1.3; }
.hop-arrow { flex: none; color: var(--c-ink-2); }

@media (max-width: 60rem) {
  .arch { grid-template-columns: 1fr; }
  .hop { flex-direction: row; width: auto; padding: var(--space-xs) 0; }
  .hop-arrow { transform: rotate(90deg); }
}
@media (max-width: 40rem) {
  .page-head .notice { font-size: var(--text-sm); }
  .lead { font-size: var(--text-base); }
  .block { margin-top: var(--space-xl); }
  .plays > div { grid-template-columns: 1fr; gap: var(--space-2xs); }
  .figures { gap: var(--space-sm) var(--space-xl); }
}
</style>
