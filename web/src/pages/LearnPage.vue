<script setup lang="ts">
// 學習地圖：把這個網站當教材，學資料分析、統計和看圖。觀念由淺到深分五段（第五段「看穿別人的局」：只講怎麼認出、該問什麼），每個觀念連到示範它的報表和那一張圖。
// 報表網址含截至期別，每期都會變：連結在執行時解析——抓報表清單（api.reports()），
// 每個（策略, 彩種）取預設參數系列（slug 沒有參數後綴）最新的一份；這個彩種沒有就用另一個彩種；清單載不到就連 /reports。
// 圖的位置：報表有段落標題時才有 #sec-N 錨點（ReportView），只連真的存在的；其他只在文字裡寫圖名。
// 隱藏報表一律不連：公開的 /api/reports 本來就不列，這裡不用另外排除。
// 「看過了」只記在這台裝置（localStorage，讀寫失敗就當沒記）。
// 紅線：不寫推薦號碼，不說能提高中獎機率。
// 會隨資料變動的數字（某份報表的 p 值、幾條規則、幾種策略）後面標「寫這段時：…」（AS_WRITTEN，和 reportCatalog 同一個）；
// 開獎總期數在執行時取（/api/draws 的 total）。
import { computed, ref, watch } from 'vue'
import { RouterLink, useRoute, useRouter, type RouteLocationRaw } from 'vue-router'
import { api, GAMES, type GameCode, type ReportMeta } from '../api'
import { useAsync } from '../composables/useAsync'
import { useGame } from '../composables/useGame'
import { gameName } from '../format'
import GameSwitch from '../components/GameSwitch.vue'
import { AS_WRITTEN, baseTitle, parseSlug } from '../components/report/reportCatalog'
import { num } from '../format'

const W = `（${AS_WRITTEN}）`

// ---------- 彩種：全站共用；網址 ?game= 優先 ----------
const route = useRoute()
const router = useRouter()
const { game } = useGame()
const q = Array.isArray(route.query.game) ? route.query.game[0] : route.query.game
if (typeof q === 'string' && (GAMES as readonly string[]).includes(q)) game.value = q as GameCode
watch(game, (g) => {
  if (route.name === 'learn' && route.query.game !== g) router.replace({ query: { ...route.query, game: g } })
}, { immediate: true })

// ---------- 課程內容 ----------
/** 去看：report = 策略名稱（或 'sim' = 模擬選號頁）；sec = 報表裡的段落錨點（#sec-N，只填真的存在的）。 */
type Go = {
  report: string
  /** 只在某個彩種才看得到這個結果時填（例如大樂透才有的結果）。 */
  game?: GameCode
  sec?: number
  look: string
  notice: string
}
type Check = { q: string; a: string }
type Lesson = { name: string; en: string; one: string; plain: string; life: string; go: Go[]; checks: Check[] }
type Stage = { title: string; desc: string; lessons: Lesson[] }

/** 清單載不到時用的報表名稱（載到了就用報表本身的標題）。 */
const FALLBACK_TITLE: Record<string, string> = {
  recent_frequency: '近期出現率 vs 下期機率',
  sum_distribution: '號碼和值分布',
  gap_boxplot: '號碼間隔分布（箱形圖）',
  baccarat_road: '看路有沒有用（百家樂玩法）',
  cold_numbers: '冷號回測',
  hot_numbers: '熱號回測',
  fixed_numbers: '固定號碼回測（對照組）',
  strategy_ranking: '選號策略排行榜',
  ticket_ev: '買一注理論上值多少錢',
  wheel_backtest: '包牌試算',
  randomness_audit: '開獎隨機性體檢',
  evolve_overfit: '演化選號（過度擬合示範）',
  ml_predict: '下一期預測：機器學習 vs 簡單方法',
  number_popularity: '大家愛選哪些號碼',
  sales_calendar: '開獎日曆與銷售',
  sim: '模擬選號',
}

const STAGES: Stage[] = [
  {
    title: '先認識「隨機」',
    desc: '先知道純運氣長什麼樣子，之後才分得出「有東西」和「只是運氣」。',
    lessons: [
      {
        name: '隨機波動', en: 'random variation',
        one: '就算每個號碼機率完全一樣，開出的次數也一定有多有少。',
        plain: '丟 100 次公平的硬幣，很少剛好 50 次正面，48 或 53 次都很正常。開獎也一樣：每個號碼機率相同，但一段期間下來，總有幾個號碼開得特別多、幾個特別少。報表裡的淺灰色帶，就是「純靠運氣」時九成情況會落在的範圍，長條在灰色帶裡就是正常波動。',
        life: '一家店這個月營業額比上個月少 8%，不一定是出了問題；每個月本來就會上下跑，要先知道平常跑多大，才知道這次算不算異常。',
        go: [
          { report: 'recent_frequency', look: '「第一區：近 30 期各號碼開出次數」那張圖', notice: '洋紅長條高高低低，但頂端大多落在淺灰色帶裡。' },
          { report: 'sim', look: '「累計損益」折線', notice: '模擬選號才開始不久，對獎的期數還很少；之後每期更新時，看各方法的線怎麼上下跳、暫時領先的是不是常換人。' },
        ],
        checks: [
          { q: '有一個號碼的長條明顯比別人高，但還在灰色帶裡。這代表什麼？', a: '代表它多出來的次數，純靠運氣也很常見，不能說這個號碼「比較會開」。' },
        ],
      },
      {
        name: '理論分布', en: 'theoretical distribution',
        one: '「純隨機會長什麼樣子」可以事先算出來，不用猜。',
        plain: '每個號碼的機率已知，就能用數學算出各種結果出現的比例。例如 6 個號碼加起來的總和：很小或很大的總和組合很少，中間的組合很多，所以畫出來是中間高、兩邊低的鐘形。號碼隔幾期才再開，也有算得出來的理論分布：大多隔幾期就再開，偶爾會隔很久。',
        life: '班上同學的身高大多集中在平均附近，特別高和特別矮的都少；不用量全國的人，也大概知道分布的形狀。',
        go: [
          { report: 'sum_distribution', look: '「和值分布」那張圖', notice: '實際長條和理論曲線幾乎疊在一起。' },
          { report: 'gap_boxplot', look: '「第一區：每個號碼隔幾期才再開出」那張箱形圖', notice: '每個號碼的箱子位置都差不多，偶爾隔很久（鬚很長）是正常的。' },
        ],
        checks: [
          { q: '如果實際的和值分布明顯偏離理論曲線，第一步應該懷疑什麼？', a: '先懷疑資料或算法（例如漏了期別、號碼池變了），再懷疑開獎本身。理論是可以驗算的，資料錯誤比較常見。' },
        ],
      },
      {
        name: '小樣本', en: 'small samples',
        one: '資料越少，波動看起來越誇張；資料越多，越貼近理論。',
        plain: '只看最近 10 期，一個號碼開 0 次或 4 次都很常見，看起來差很多；看最近 100 期，大家的次數就會往理論值靠攏。同樣的高低差，在小樣本裡是正常的，在大樣本裡才可能值得注意。所以看任何結果，都要先問「這是幾筆資料算出來的」。',
        life: '一家新餐廳只有 3 則評論，平均 5 顆星或 2 顆星都說明不了什麼；有 500 則評論的平均分數才比較可信。',
        go: [
          { report: 'recent_frequency', look: '「第一區：近 10 期各號碼開出次數」和「第一區：近 100 期各號碼開出次數」兩張圖對照', notice: '近 10 期每個號碼平均只開 1 到 2 次，正常範圍大約是 0 到 3、4 次，多開 1、2 次看起來就像翻倍；近 100 期的灰色帶雖然比較寬，但和平均值比起來，高低差小得多。（各窗口的正常範圍列在「第一區：各窗口的正常波動範圍」表。）' },
          { report: 'sim', look: '各方法成績表的回收率', notice: '剛開始只對獎幾期，各方法的回收率可能差很多；中一個小獎就能讓某個方法暫時領先，多數只是運氣。' },
        ],
        checks: [
          { q: '某個方法在模擬選號頭 5 期回收率 300%，可以說它有效嗎？', a: '不行。5 期太少，中一個小獎就能讓回收率暴增；要和電腦隨機選號在同樣期數下的波動範圍比。' },
        ],
      },
      {
        name: '賭徒謬誤', en: "gambler's fallacy",
        one: '「很久沒開了，所以快開了」是錯的：每一期都是獨立的。',
        plain: '開獎機不記得上一期開了什麼。一個號碼已經 30 期沒開，下一期開出的機率還是一樣。連續開單數很多期之後，下一期開雙數的機率也還是一半。覺得「該輪到了」，是人腦對隨機的錯覺。',
        life: '輪盤連開 10 次紅色，很多人搶著押黑色；但輪盤每一轉都是重新開始，黑色的機率沒有變高。',
        go: [
          { report: 'baccarat_road', look: '「已連開 N 期之後，下一期換邊的比例」那張圖', notice: '不管已經連開幾期，下一期換邊的比例都在 50% 上下，大多落在灰色帶裡。連開越多期的樣本越少，灰色帶越寬；8 個點裡偶爾有一個稍微超出帶外，純隨機時也很常見。' },
          { report: 'cold_numbers', look: '「總覽：策略 vs 電腦隨機選號」表', notice: '專選最久沒開的號碼，成績落在電腦隨機選號的範圍裡。' },
        ],
        checks: [
          { q: '一個號碼遺漏 40 期，比平常久很多。下一期開出它的機率是多少？', a: '和其他號碼一樣（威力彩第一區是 6/38）。遺漏多久不影響下一期。' },
        ],
      },
    ],
  },
  {
    title: '比較要公平',
    desc: '一個數字本身沒有意義，要和「什麼都不做」或「純靠運氣」在同樣條件下比，才知道好不好。',
    lessons: [
      {
        name: '對照組', en: 'control group',
        one: '沒有對照，結果就沒有意義。',
        plain: '說一個選號方法「十年中了 300 次獎」聽起來很厲害，但隨便選號十年也會中差不多次數。所以每份回測都同時跑很多組電腦隨機選號，條件完全一樣（同樣期數、每期一注、同樣獎金），看策略有沒有跑出隨機的範圍。每期都買 1 2 3 4 5 6 也是一種對照：連這種選法都和其他方法差不多。',
        life: '新藥試驗一定有一組吃安慰劑；不然病人自己好起來，也會被當成藥有效。',
        go: [
          { report: 'hot_numbers', look: '「總覽：策略 vs 電腦隨機選號」表和「累積損益（每期 1 注）」圖', notice: '策略的數字和那條線，都落在電腦隨機選號的範圍裡。' },
          { report: 'fixed_numbers', look: '同樣的「總覽」表', notice: '每期都買 1 2 3 4 5 6，有中任何獎的期數比例一樣落在電腦隨機選號的範圍裡，和其他「有道理」的方法分不出高下。' },
        ],
        checks: [
          { q: '某方法的報酬率是 −45%，這算好還是壞？', a: '單看說不出來。要看電腦隨機選號在同樣條件下的範圍；如果隨機也大多在 −45% 附近，就只是正常的結果。' },
        ],
      },
      {
        name: '離群值與平均', en: 'outliers',
        one: '一筆特別大的數字，可以把整個平均拉走。',
        plain: '頭獎幾億元，只要有一個方法在回測裡剛好中一次頭獎，它的平均報酬就會變成全場第一，但這只是那一次的運氣。所以排行榜改用「固定獎回收率」排名：只算固定金額的小獎，不算很少開出的大獎，比較能看出一般情況。看平均時，要記得問「是不是被一兩筆極端值主導」。',
        life: '一間小公司 9 個人月薪 4 萬、老闆月薪 200 萬，「平均月薪約 24 萬」完全不能代表員工的收入；中位數 4 萬比較準。',
        go: [
          { report: 'strategy_ranking', look: '最上面那張散點圖（灰點是電腦隨機選號，洋紅點是策略），和排行表裡的報酬率、最大一筆獎金', notice: '如果某個方法在回測裡中過一次大獎，它的報酬率會比其他方法高出一大截，但那一筆一拿掉就和別人差不多。' },
        ],
        checks: [
          { q: '兩個方法，一個報酬率 +200%、一個 −50%，但前者是因為中了一次頭獎。哪個比較「好」？', a: '都說不上好。去掉那一筆後兩者可能差不多；一次大獎是運氣，不會重複發生。' },
        ],
      },
      {
        name: '期望值', en: 'expected value',
        one: '重複很多次時，平均每次拿回多少。',
        plain: '把每個獎項的中獎機率乘上獎金，全部加起來，就是買一注平均能拿回多少錢。歷史上各期平均下來，買 100 元，威力彩大約拿回 43 元、大樂透大約 55 元，而且這還是稅前，領獎扣稅後更少；其餘大部分拿去做公益和營運。就算某一期彩池很大、期望值超過 100%，也只是「重買無數次的平均」：買一注的你，幾乎一定什麼都沒中。',
        life: '保險公司收的保費，平均一定比理賠多；你買保險是為了避免大損失，不是因為期望值划算。',
        go: [
          { report: 'ticket_ev', sec: 1, look: '「每一期買一注的期望值比」那張圖', notice: '大部分期別在 100% 以下很遠；偶爾彩池很大時才接近或超過。' },
          { report: 'ticket_ev', sec: 2, look: '「打平線：賣出越多注，需要的彩池越大」那張圖', notice: '賣出的注數越多，中頭獎時越可能要和別人平分，所以打平需要的彩池也跟著變大。' },
        ],
        checks: [
          { q: '期望值比 110% 的那一期，買一注一定划算嗎？', a: '不一定。期望值是很多次的平均，買一注幾乎都是什麼都沒中；而且這個數字是稅前，扣稅後常常就不到 100% 了。（和其他得主平分，報表已經算進去。）' },
        ],
      },
      {
        name: '變異數與風險', en: 'variance and risk',
        one: '期望值一樣，過程可以差很多。',
        plain: '包牌和同樣預算各自亂買，長期平均拿回的錢差不多，但包牌大部分期別什麼都沒中，偶爾才一次中好幾個獎；亂買則常常有小獎。這種「結果分散程度」就是變異數。注碼法（例如輸了就加倍的馬丁格爾）也改變不了期望值，只是把風險變成「大多時候小贏、偶爾一次爆掉」。',
        life: '兩檔基金平均年報酬都是 5%，一檔每年穩穩 4–6%，另一檔有時 +40%、有時 −30%；對要用錢的人來說差很多。',
        go: [
          { report: 'wheel_backtest', sec: 3, look: '「有中獎的期數比例：包牌 vs 同預算隨機選號」圖和「結果的形狀」表', notice: '回收率差不多，但包牌有中獎的期數比例低很多，波動比較大。' },
          { report: 'baccarat_road', look: '「資金曲線」和「1000 個隨機下注的人：各注碼法爆倉的比例」兩張圖', notice: '換注碼法不會讓勝率變高；平注沒有人爆倉，馬丁格爾（上限 256）大約三分之一的人爆倉。' },
        ],
        checks: [
          { q: '馬丁格爾「每次輸都加倍，贏一次就全部賺回來」，問題在哪？', a: '錢和下注上限是有限的，連輸幾次就押不下去；它只是把很多次小贏換成一次大輸，期望值沒有變。' },
        ],
      },
    ],
  },
  {
    title: '小心被數據騙',
    desc: '找得夠久，一定會「發現」東西。這一段講怎麼分辨真的發現和搜尋出來的巧合。',
    lessons: [
      {
        name: '多重檢定', en: 'multiple testing',
        one: '檢查 20 件事，純靠運氣大約也會有 1 件看起來「顯著」。',
        plain: 'p 值是：假設其實沒有差別（純隨機），出現這麼極端或更極端結果的機率。p < 0.05 就是這種結果純靠運氣不到 20 次才 1 次。但同時檢查 20 項，就等於給運氣 20 次機會，平均會有 1 項碰巧過關。Bonferroni 校正的做法很簡單：檢查幾項，就把門檻除以幾，例如 23 項時門檻變成 0.05 ÷ 23 ≈ 0.002。這樣就算全部都沒有差別，23 項裡「至少有一項被誤判成有差」的機率也不超過 5%。',
        life: '新聞說「某食物和某疾病有關」，常常是研究了上百種食物和疾病的組合，挑出碰巧顯著的一組來報。',
        go: [
          { report: 'randomness_audit', look: '最上面「所有檢查項目一覽」表', notice: '比較「單看這一項」和「多重檢定後」兩欄：有些項目單看「看起來有差」，校正後就變回「正常」。' },
          { report: 'randomness_audit', sec: 6, look: '「全部 p 值由小到大 vs 純隨機時的期望」那張圖', notice: '實際的 p 值和純隨機時的對角線差不多，少數幾個小 p 值是預期中的。' },
          { report: 'baccarat_road', look: '「27 條看路規則的勝率偏離」那張圖', notice: '單看有幾條規則「看起來有差」，考慮一次檢查 27 條之後就都不算了。' },
        ],
        checks: [
          { q: `威力彩那份報表的 27 條看路規則有 6 條 p < 0.05${W}。可以說這 6 條有用嗎？`, a: '不行。這 6 條其實是 3 對正反押法（例如「跟龍」和「斬龍」押相反邊，一條偏高，另一條一定偏低），等於只有 3 個結果；純隨機時 27 條裡平均也有約 1.4 條 p < 0.05。一次檢查 27 條，門檻要改成 0.05 ÷ 27 ≈ 0.0019，最小的 p 值約 0.02，差得很遠。' },
        ],
      },
      {
        name: '過度擬合', en: 'overfitting',
        one: '規則找得夠多，一定有一條在過去看起來很準，但對未來沒用。',
        plain: '讓電腦從兩千多條選號規則裡挑過去最準的一條，它在過去的成績一定很好看，但那是「挑」出來的，碰巧符合這段歷史的雜訊。拿去測沒看過的期數，成績就掉回理論值。更直接的證據：用完全隨機的假開獎紀錄做同樣的事，也挑得出一樣「準」的規則。',
        life: '回頭看過去十年的股價，一定找得到某個指標組合每次都「預測」對漲跌；但用它投資未來，通常就不靈了。',
        go: [
          { report: 'evolve_overfit', sec: 1, look: '「每一代的成績」那張圖', notice: '訓練期的線一路往上，測試期的線一直停在理論附近。' },
          { report: 'evolve_overfit', sec: 3, look: '「實際資料 vs 隨機假資料」那張圖', notice: '假資料的訓練期最佳成績，和實際資料差不多好。' },
        ],
        checks: [
          { q: '一條規則在過去 500 期的命中率遠高於理論，下一步該做什麼？', a: '拿它去測完全沒用來挑規則的期數，也用隨機假資料重做一次挑選，看真資料是不是真的比較特別。' },
        ],
      },
      {
        name: '往前驗證', en: 'walk-forward validation',
        one: '只用過去預測下一期，在模型從沒看過的資料上打分數。',
        plain: '做法是每一期都假裝自己站在那一天：只用那天之前的開獎做預測，再拿當期實際結果對答案，然後往前走一期。（本站的機器學習每 100 期重新訓練一次，訓練資料也只用重新訓練那天之前的期別。）這樣得到的成績才代表「真的拿來用」時的表現。用全部資料訓練再回頭考同一批資料，等於先看過答案，成績一定虛高。',
        life: '考前拿到考古題的答案背熟，模擬考會考很好；但真正的考試換了題目，才知道自己會不會。',
        go: [
          { report: 'ml_predict', sec: 1, look: '「第一區｜往前驗證：前 6 名平均命中幾個」和「第一區｜累計比理論多中幾個」兩張圖', notice: `機器學習都落在電腦隨機選號的範圍裡，累計線沒有穩定往上爬。簡單方法偶爾有一個跑出範圍（例如${AS_WRITTEN.replace('：', '的')}大樂透的熱號），但 5 個方法一起比，有一個碰巧超出很常見。` },
          { report: 'evolve_overfit', sec: 2, look: '「訓練期成績 vs 測試期成績」那張圖', notice: '同一條規則，訓練期好看，測試期掉回理論。' },
        ],
        checks: [
          { q: '一個模型用 2008–2026 年全部資料訓練，再算 2008–2026 年的命中率，問題在哪？', a: '它考的是自己看過的資料，等於先知道答案；要看它沒看過的期數的成績。' },
        ],
      },
      {
        name: '校準', en: 'calibration',
        one: '模型說 20%，實際上真的有兩成會發生嗎？',
        plain: '一個好的機率預測，不只要排序對，數字本身也要對：把所有「說 20%」的情況集合起來，實際發生的比例應該接近 20%。校準圖把預測機率和實際比例畫在一起，貼著對角線就是校準得好。開獎的情況是：不管模型或近期頻率說多少，實際開出比例都貼著理論機率，代表模型說的高低都是雜訊。',
        life: '氣象預報說「降雨機率 70%」的日子，長期下來真的大約七成有下雨，這個預報才值得信任。',
        go: [
          { report: 'ml_predict', sec: 1, look: '「第一區｜校準：機器學習說幾 %，實際開出幾 %」那張圖', notice: '模型給的機率有高有低，但實際開出比例幾乎是一條水平線。' },
          { report: 'recent_frequency', look: '「校準：近 10 期開了幾次 vs 下一期實際開出比例」那張圖', notice: '近 10 期開得多或少，下一期實際開出比例都差不多。' },
        ],
        checks: [
          { q: '威力彩的校準圖上，梯度提升說約 20% 的那一組號碼，實際開出比例大約 15%，和理論機率 6/38 ≈ 15.8% 差不多。代表什麼？', a: '代表模型高估了，那個「20%」沒有根據；這些號碼實際上就是理論機率。' },
        ],
      },
    ],
  },
  {
    title: '從資料找原因',
    desc: '前面都在問「有沒有差」，這一段開始問「差多少、為什麼」，以及結論可以說到哪裡。',
    lessons: [
      {
        name: '迴歸分析', en: 'regression',
        one: '估計在其他因素都一樣時，某個因素每多一單位，結果平均差多少。',
        plain: '開獎號碼的機率都一樣，但中獎人數不一樣：很多人用生日選號，所以開出越多 31 以下的號碼，中獎的人越多。迴歸可以把「每多一個 31 以下的號碼，中獎注數比理論多幾 %」估成一個數字，同時控制年份等其他因素。迴歸本身只量出「一起變動多少」，「因為大家用生日選號」是對這個數字的解釋。這只影響中了之後和幾個人分，不影響中獎機率。',
        life: '房價和坪數、屋齡、離捷運站多遠都有關；迴歸可以估「其他條件一樣時，每多一坪大約貴多少」。',
        go: [
          { report: 'number_popularity', sec: 1, look: '「開出幾個 31 以下的號碼 vs …比值」那張圖，和下面的「用開出號碼的特徵解釋比值（…迴歸）」表', notice: '31 以下的號碼越多，比值越高；迴歸表給出每多一個大約多幾 %，以及誤差範圍。' },
        ],
        checks: [
          { q: '大樂透的迴歸表說「每多一個 31 以下的號碼，中獎注數約多 1.7%（95% 範圍約 +1.2% ～ +2.1%）」。選 31 以上的號碼會比較容易中獎嗎？', a: '不會。中獎機率每組都一樣；它只代表選冷門號碼的人，中了之後平均和比較少人分。' },
        ],
      },
      {
        name: '相關不等於因果、混淆因子', en: 'correlation vs causation, confounders',
        one: '兩件事一起變動，可能是背後有共同的原因。',
        plain: '大樂透在春節前後，每一期頭獎比較常有人中，不是因為過年運氣比較好，而是春節大家買得特別多：賣出的注數多，有人中的機會自然變大。「銷售量」就是同時影響兩件事的混淆因子。看到兩件事相關時，先想有沒有第三個因素同時推動它們。',
        life: '冰淇淋賣得多的月份，溺水事件也比較多；不是冰淇淋造成溺水，而是夏天同時讓兩者變多。',
        go: [
          { report: 'number_popularity', sec: 1, look: '「每期中獎注數 ÷ 理論注數」那張圖', notice: '中獎人數先除以銷售量算出的理論注數，扣掉「買得多」的影響之後，比值才看得出選號的偏好。' },
          { report: 'sales_calendar', look: '「近 4 年每個開獎日的銷售額」那張日曆圖（手機上只畫最近 2 年）', notice: '春節、大彩池的期別銷售明顯變高。' },
        ],
        checks: [
          { q: '大彩池的期別比較常有人中頭獎。是彩池大讓號碼比較好中嗎？', a: '不是。彩池大吸引更多人買，賣出的注數多，有人中的機會才變大；每一注的機率沒變。' },
        ],
      },
      {
        name: '把結論說得剛好', en: 'stating conclusions honestly',
        one: '不誇大，也不隱瞞：說清楚證據有多強、看不出什麼。',
        plain: `「勉強顯著」、「和隨機一致」、「沒有證據」都是精確的說法，各有意思。「沒找到差別」不等於「證明沒有差別」，只代表這份資料看不出來。大樂透「第 2 個開出的球」是個好例子${W}：p 值 0.0006，用這份報表的 23 項校正後是 0.013，用兩個彩種合計 45 項校正後是 0.026，都還小於 0.05；但如果把兩份報表裡全部 123 個 p 值（再加上不列入多重檢定的「開出順序 × 分年代」那些）都算進去，校正後約 0.07，就不算顯著了。結論會隨「算幾項」改變，就該說成「勉強顯著」。而且中獎只看是哪 6 個號碼，和開出順序無關。`,
        life: '民調差距在誤差範圍內，新聞應該寫「兩人不相上下」，而不是「某人領先」。',
        go: [
          { report: 'randomness_audit', game: 'lotto649', sec: 2, look: '「開出順序」段落的「每個開出順序各自檢查一次」表', notice: '第 2 個開出的球 p 值特別小，其他順序正常。' },
          { report: 'randomness_audit', game: 'lotto649', sec: 6, look: '「多重檢定總結」表', notice: `最小的 p 值用 23 項、45 項校正後分別是 0.013、0.026${W}，離 0.05 的門檻不遠；同一個 p 值，算進來的檢查項目越多，校正後越大。` },
        ],
        checks: [
          { q: '開獎隨機性體檢「找不到不隨機的證據」，可以說「開獎已被證明是完全隨機」嗎？', a: '不行。只能說這些檢查都和隨機一致；檢查看不出的地方，資料沒辦法回答。' },
          { q: '「第 2 個開出的球」校正後仍然有差，可以拿來選號嗎？', a: '不行。中獎只看開出的 6 個號碼，和順序無關；而且差距很小，算上所有檢查之後也只是邊緣。' },
        ],
      },
    ],
  },
  {
    title: '看穿別人的局',
    desc: '學會前面的觀念，就看得懂別人怎麼用數字讓人入局。每一課都講怎麼認出來、該問哪一個問題，不是教人怎麼做。',
    lessons: [
      {
        name: '倖存者偏差', en: 'survivorship bias',
        one: '你只聽得到贏的人，輸的人不會出來講。',
        plain: '「某彩券行開出 20 次頭獎」聽起來很神，但全台有幾千家彩券行，賣得多的店本來就會開出比較多頭獎，其他幾千家沒開出的不會上新聞。同樣地，靠某方法致富的人會出書演講，用同一方法賠光的人沒有人採訪。看到成功案例，先問分母有多大。',
        life: '「我阿公每天抽菸活到 95 歲」：抽菸早早過世的人，沒有機會說這句話。',
        go: [
          { report: 'strategy_ranking', look: '最上面那張散點圖和排行表', notice: `17 種選號方式${W}裡總有一個排第一，但第一名是從很多個裡挑出來的；報表也寫了，一次比 17 個，純隨機時每張排行預期約有 1.7 個落在電腦隨機選號的範圍外。` },
        ],
        checks: [
          { q: '聽到「這個方法讓某人中了大獎」，第一個要問的問題是什麼？', a: '有多少人用過同一個方法、結果沒中？只看到成功的那一個，說明不了方法有效。' },
        ],
      },
      {
        name: '撒網式明牌', en: 'the "prophet" scam',
        one: '對很多人報不同的明牌，總有人剛好中，他就會以為對方很神。',
        plain: '一個人把不同的號碼或漲跌預測，分別傳給一大群人。開獎後，剛好猜中的那一群人收到「再下一期」的預測，其他人就不再聯絡。幾輪之後，留下來的人親眼看到對方「連中好幾次」，很容易相信並付錢。其實每一輪的預測只是分散押在所有可能上。',
        life: '詐騙群組常見「老師帶單」：群組裡看到的都是中了的截圖，你看不到其他群組收到的反向預測。',
        go: [
          { report: 'evolve_overfit', sec: 3, look: '「實際資料 vs 隨機假資料：訓練期最佳 vs 測試期」那張圖', notice: '在完全隨機的假資料上一樣挑得出「很準」的規則，可見「準過」不代表有本事。' },
        ],
        checks: [
          { q: '有人給你看他過去 5 期都報中的紀錄。要問什麼？', a: '他總共報了多少組、給了多少人，你看到的是不是開獎前就公開的全部預測？只看事後挑出來的紀錄沒有意義。' },
        ],
      },
      {
        name: '莊家優勢', en: 'house edge',
        one: '遊戲規則本身就讓莊家長期一定賺。',
        plain: '彩券每 100 元平均只拿回大約四到五成多，賭場的每一種遊戲也都設計成長期下來莊家贏。不管用什麼選號法、看什麼路，都改變不了每一注的期望值。有人宣稱「穩賺」時，先算算他要你玩的遊戲每一注期望值是多少；小於本金，玩越多次輸越多。',
        life: '保險、彩券、手遊抽卡、娛樂城都是同樣的道理：設計的人先決定好自己長期會賺多少。',
        go: [
          { report: 'ticket_ev', sec: 1, look: '「每一期買一注的期望值比」那張圖', notice: '幾乎每一期都在 100% 以下很遠；差的部分就是發行單位留下來做公益和營運的錢（這張圖是稅前，領獎時還要再扣稅）。' },
        ],
        checks: [
          { q: '一個遊戲每押 100 元平均拿回 95 元。用某種「技巧」玩一萬次，結果大概會怎樣？', a: '大約輸掉下注總額的 5%；技巧改不了期望值，玩越多次越接近這個結果。' },
        ],
      },
      {
        name: '加倍追輸', en: 'Martingale and chasing losses',
        one: '輸了就加倍，看起來很安全，直到一次長連輸把本金全部吃掉。',
        plain: '每輸一次就把下一注加倍，贏一次就把之前輸的全部贏回來還多賺一點，所以大部分時候都是小贏，看起來非常穩。但連輸的情況遲早會發生，注碼加倍幾次之後就超過本金或下注上限，一次虧光。拿「我用這個方法連贏一個月」來招攬的人，沒有告訴你那一次爆倉。',
        life: '投資虧損後加碼攤平、借錢想一次翻本，都是同一種心態；風險不是消失，而是集中到最後一次。',
        go: [
          { report: 'baccarat_road', look: '「資金曲線」和「1000 個隨機下注的人：各注碼法爆倉的比例」兩張圖', notice: '注碼法不改變勝率；1000 個隨機下注的人裡，平注沒有人爆倉，馬丁格爾（上限 256）大約三分之一爆倉。' },
        ],
        checks: [
          { q: '有人說他用加倍法「已經連續 50 天都賺錢」。這能說明方法安全嗎？', a: '不能。加倍法本來就是大部分時間小贏；要問的是遇到長連輸時會不會一次虧光，以及本金和上限夠撐幾次連輸。' },
        ],
      },
      {
        name: '先給甜頭、只報喜', en: 'selective reporting',
        one: '只給你看中的那幾次、大贏的那一筆、剛好有效的那段期間。',
        plain: '回測可以挑期間、挑參數、挑方法，挑到最好看的那一個再拿出來給人看。正確的成績應該是事先說好方法，再用它沒看過的資料一路驗證、全部列出來，包括沒中的期別。拿不出完整紀錄、或只有「過去回測」沒有「之後實際」的，都要打很大的折扣。',
        life: '廣告只放滿意顧客的推薦；基金公司只宣傳績效最好的那檔，把績效差的併掉或下架。',
        go: [
          { report: 'ml_predict', sec: 1, look: '「第一區｜往前驗證：前 6 名平均命中幾個」那張圖', notice: '每一期都只用過去預測、全部期別都列出來，成績就大多落在隨機範圍裡。' },
          { report: 'evolve_overfit', sec: 2, look: '「訓練期成績 vs 測試期成績」那張圖', notice: '只拿訓練期出來看很漂亮，加上測試期就破功。' },
        ],
        checks: [
          { q: '要判斷一個人給的「勝率 80%」可不可信，應該跟他要什麼？', a: '事先公開的完整紀錄：每一次預測都在結果出來前寫下，全部列出來（包括錯的），而且是在方法定好之後的資料上。' },
        ],
      },
      {
        name: '「保證」的條件', en: 'conditional guarantees',
        one: '「保證中獎」通常有個前提，而那個前提本身很少發生。',
        plain: '包牌常說「保證中獎」，但真正的意思是：開出的號碼裡要先有好幾個落在你選的號碼裡，才保證中某個獎。這個前提發生的機率很低，大部分期別根本達不到。聽到「保證」時，要問清楚保證的條件是什麼、條件多久才成立一次，以及沒成立時會怎樣。',
        life: '「保本型」商品可能要持有滿很多年、而且發行機構不倒才保本；「保證錄取」可能有一堆排除條款。',
        go: [
          { report: 'wheel_backtest', sec: 2, look: '「保證拿回多少」兩張圖和「保證表：每種包牌 × 中幾個」表', notice: '保證都寫在「開出的號碼有幾個在你的號碼裡」之後，這個條件本身的機率很低。' },
        ],
        checks: [
          { q: '「縮水包牌，中 4 保 3」是什麼意思？要再問什麼？', a: '意思是開出的號碼要有 4 個落在你選的號碼裡，才保證至少中 3 個號碼的獎。要再問：開出的號碼有 4 個以上落在這 10 碼裡的機率是多少？把保證表裡「中 4、5、6 個」的機率加起來，大樂透約 1.2%、威力彩約 3%。' },
        ],
      },
    ],
  },
]

// 連續編號 1..N
const numbered = computed(() => {
  let n = 0
  return STAGES.map((s) => ({ ...s, lessons: s.lessons.map((l) => ({ ...l, n: ++n })) }))
})
const total = STAGES.reduce((n, s) => n + s.lessons.length, 0)

// ---------- 報表連結（執行時解析） ----------
const list = useAsync(() => api.reports())
// 兩個彩種合計的開獎期數（不分彩種查一次，只要 total）；取不到就寫「約 4,000」
const drawCount = useAsync(async () => (await api.draws({ limit: 1 })).total)

/** 策略 → 彩種 → 預設參數系列（沒有參數後綴）最新的一份。 */
const latest = computed(() => {
  const m: Record<string, Partial<Record<GameCode, ReportMeta>>> = {}
  for (const r of list.data.value ?? []) {
    const p = parseSlug(r.slug)
    if (p.suffix || !r.game) continue
    const g = r.game as GameCode
    const byGame = (m[p.strategy] ??= {})
    const prev = byGame[g]
    if (!prev || (r.as_of_period ?? 0) > (prev.as_of_period ?? 0)) byGame[g] = r
  }
  return m
})

type Resolved = { to: RouteLocationRaw; title: string; gameNote: string }
function resolve(go: Go): Resolved {
  if (go.report === 'sim') return { to: { path: '/sim', query: { game: game.value } }, title: FALLBACK_TITLE.sim, gameNote: '' }
  const fallback: Resolved = { to: '/reports', title: FALLBACK_TITLE[go.report] ?? go.report, gameNote: '' }
  const byGame = latest.value[go.report]
  if (!byGame) return fallback
  const want = go.game ?? game.value
  const order = [want, ...GAMES.filter((g) => g !== want)]
  const g = order.find((x) => byGame[x])
  if (!g) return fallback
  const r = byGame[g]!
  const note = g !== game.value ? (go.game ? `（這個結果在${gameName(g)}）` : `（只有${gameName(g)}）`) : ''
  return {
    to: go.sec ? { path: `/reports/${r.slug}`, hash: `#sec-${go.sec}` } : `/reports/${r.slug}`,
    title: baseTitle(r.title),
    gameNote: note,
  }
}

// ---------- 看過了（只記在這台裝置） ----------
const SEEN_KEY = 'labs-lotto-learn-seen'
function readSeen(): number[] {
  try {
    const v = JSON.parse(localStorage.getItem(SEEN_KEY) ?? '[]')
    return Array.isArray(v) ? v.filter((x): x is number => typeof x === 'number') : []
  } catch {
    return []
  }
}
const seen = ref(new Set(readSeen()))
function toggleSeen(n: number) {
  const s = new Set(seen.value)
  if (s.has(n)) s.delete(n)
  else s.add(n)
  seen.value = s
  try {
    localStorage.setItem(SEEN_KEY, JSON.stringify([...s].sort((a, b) => a - b)))
  } catch { /* 私密視窗等存不了：只在這次瀏覽有效 */ }
}
const seenCount = computed(() => [...seen.value].filter((n) => n >= 1 && n <= total).length)
const pad = (n: number) => String(n).padStart(2, '0')
</script>

<template>
  <div class="learn">
    <header class="page-head">
      <div class="head-text">
        <h1>學習地圖</h1>
        <p class="notice">開獎為隨機，統計不能預測中獎。這一頁把本站的報表當教材，學資料分析、統計和看圖。</p>
      </div>
      <GameSwitch />
    </header>

    <section class="intro" aria-label="為什麼用彩券資料學統計">
      <p>
        彩券是很好的統計教材：每一種結果的真實機率都能精確算出來，所以任何方法有沒有騙到你，都可以對答案。這裡有 <span class="num">{{ drawCount.data.value ? num(drawCount.data.value) : '約 4,000' }}</span> 期免費、乾淨的開獎資料（兩個彩種合計），而且在這裡犯錯不用花一毛錢。
      </p>
      <p class="muted small">
        觀念由淺到深分成五段，最後一段講怎麼看穿別人用數字設的局，每一課都連到示範它的報表和那一張圖。報表連結用{{ gameName(game) }}最新一期；某份報表只有另一個彩種時會註明。
        <span v-if="list.error.value">（報表清單暫時載不到，連結先連到報表列表。）</span>
        報表每期重做，文中引用的個別數字標了「{{ AS_WRITTEN.split('：')[0] }}」的，是寫那段時的結果，現在打開可能略有不同。
      </p>
      <p class="progress small" aria-live="polite">
        看過 <span class="num">{{ seenCount }}</span> / <span class="num">{{ total }}</span> 課
        <span class="muted xs">（只記在這台裝置）</span>
      </p>
    </section>

    <section v-for="(stage, si) in numbered" :key="stage.title" class="stage" :aria-labelledby="`stage-${si + 1}`">
      <header class="section-head">
        <h2 :id="`stage-${si + 1}`"><span class="stage-no">第 {{ ['一', '二', '三', '四', '五'][si] }} 段</span>{{ stage.title }}</h2>
      </header>
      <p class="stage-desc">{{ stage.desc }}</p>

      <ol class="lessons">
        <li v-for="l in stage.lessons" :key="l.n" :id="`lesson-${l.n}`" class="sheet lesson" :class="{ seen: seen.has(l.n) }">
          <header class="lesson-head">
            <span class="lesson-no num" aria-hidden="true">{{ pad(l.n) }}</span>
            <h3 class="lesson-title">
              <span class="visually-hidden">第 {{ l.n }} 課：</span>{{ l.name }} <span class="en">{{ l.en }}</span>
            </h3>
            <button type="button" class="seen-btn" :aria-pressed="seen.has(l.n)" @click="toggleSeen(l.n)">
              {{ seen.has(l.n) ? '✓ 看過了' : '看過了' }}
            </button>
          </header>

          <p class="one"><strong>{{ l.one }}</strong></p>
          <p class="plain">{{ l.plain }}</p>

          <h4 class="label">生活中的例子</h4>
          <p class="life">{{ l.life }}</p>

          <h4 class="label">去看</h4>
          <ul class="goto">
            <li v-for="(go, gi) in l.go" :key="gi">
              <template v-for="r in [resolve(go)]" :key="String(gi)">
                <RouterLink :to="r.to" class="goto-link">{{ r.title }}<span v-if="r.gameNote" class="muted xs note">{{ r.gameNote }}</span></RouterLink>
                <span class="goto-look">看{{ go.look }}。</span>
                <span class="goto-notice">注意：{{ go.notice }}</span>
              </template>
            </li>
          </ul>

          <h4 class="label">看完問自己</h4>
          <div v-for="(c, ci) in l.checks" :key="ci" class="check">
            <p class="check-q">{{ c.q }}</p>
            <details>
              <summary>看答案</summary>
              <p>{{ c.a }}</p>
            </details>
          </div>
        </li>
      </ol>
    </section>

    <section class="well checklist" aria-labelledby="checklist-h">
      <h2 id="checklist-h">看任何一張圖（或任何人給的數字），先問這幾件事</h2>
      <ol>
        <li>橫軸、縱軸各是什麼？單位是什麼？</li>
        <li>拿來比較的線或色帶是什麼（理論值、電腦隨機選號）？</li>
        <li>這是幾筆資料算出來的？</li>
        <li>同時檢查了幾件事？</li>
        <li>這是用過去的資料，還是模型沒看過的資料？</li>
        <li>這個人怎麼賺錢？他讓我看到的是全部嗎？</li>
      </ol>
    </section>

    <p class="foot">開獎為隨機，統計不能預測中獎。公開的報表只放各方法的往前驗證成績；方法對下一期的輸出只在站主專區，而且一定和同一方法的成績、理論值、電腦隨機選號並列，不是推薦號碼。</p>
  </div>
</template>

<style scoped>
.visually-hidden { position: absolute; width: 1px; height: 1px; overflow: hidden; clip-path: inset(50%); white-space: nowrap; }

.page-head { align-items: end; }
.head-text { min-width: 0; flex: 1 1 28rem; }
.page-head .notice { margin-top: var(--space-xs); color: var(--c-ink-2); font-size: var(--text-base); max-width: 52ch; }

.intro { margin-top: var(--space-lg); max-width: 72ch; }
.intro > * + * { margin-top: var(--space-xs); }
.intro > p:first-child { font-size: var(--text-lg); line-height: 1.6; color: var(--c-ink); }
.progress { color: var(--c-ink-2); }

.stage { margin-top: var(--space-2xl); }
.stage-no { margin-right: var(--space-sm); font: 500 var(--text-sm)/1 var(--font-body); color: var(--c-muted); vertical-align: 0.15em; }
.stage-desc { color: var(--c-ink-2); font-size: var(--text-sm); max-width: 70ch; }

.lessons { list-style: none; margin: var(--space-md) 0 0; padding: 0; display: grid; grid-template-columns: repeat(auto-fill, minmax(min(100%, 30rem), 1fr)); gap: var(--space-lg); }
.lesson { min-width: 0; scroll-margin-top: 72px; }
.lesson.seen { border-top-color: var(--c-rule-2); }
.lesson-head { display: flex; align-items: baseline; gap: var(--space-sm); flex-wrap: wrap; }
.lesson-no { font-size: var(--text-xl); color: var(--c-muted); line-height: 1; }
.lesson-title { flex: 1 1 12rem; min-width: 0; font-size: var(--text-lg); }
.en { margin-left: var(--space-2xs); font: 400 var(--text-xs)/1 var(--font-body); color: var(--c-muted); letter-spacing: 0; }
.seen-btn {
  appearance: none; cursor: pointer; white-space: nowrap; min-height: 32px; padding: 0 var(--space-sm);
  font: 500 var(--text-xs)/1 var(--font-display); color: var(--c-muted);
  background: transparent; border: var(--rule-hair) solid var(--c-rule); border-radius: var(--radius-control);
}
@media (hover: hover) { .seen-btn:hover { color: var(--c-ink); border-color: var(--c-rule-2); } }
.seen-btn[aria-pressed="true"] { color: var(--c-ink); border-color: var(--c-rule-2); box-shadow: inset 0 -2px 0 var(--c-accent); }

.one { margin-top: var(--space-sm); color: var(--c-ink); line-height: 1.5; }
.one strong { font-weight: 600; }
.plain, .life { margin-top: var(--space-2xs); line-height: 1.65; max-width: 68ch; }
.life { color: var(--c-ink-2); }
.lesson .label { display: block; margin-top: var(--space-md); padding-top: var(--space-xs); border-top: var(--rule-hair) solid var(--c-rule); font-size: var(--text-xs); }

.goto { list-style: none; margin: var(--space-2xs) 0 0; padding: 0; }
.goto li { line-height: 1.6; }
.goto li + li { margin-top: var(--space-md); }
/* 連結自己一行，點擊區至少 44px（觸控）；下面接「看哪張圖」與「注意」 */
.goto-link { display: flex; align-items: center; flex-wrap: wrap; width: fit-content; max-width: 100%; min-height: 36px; font-weight: 600; }
.goto-link .note { margin-left: var(--space-2xs); font-weight: 400; }
.goto-look { display: block; }
.goto-notice { display: block; color: var(--c-muted); font-size: var(--text-sm); }

.check + .check { margin-top: var(--space-sm); }
.check-q { margin-top: var(--space-2xs); line-height: 1.6; }
.check details { margin-top: var(--space-2xs); }
.check summary {
  cursor: pointer; display: list-item; width: fit-content; padding: 6px 0;
  font: 500 var(--text-sm)/1.3 var(--font-display); color: var(--c-muted);
}
@media (hover: hover) { .check summary:hover { color: var(--c-ink); } }
.check details[open] summary { color: var(--c-ink); }
.check details p { padding: var(--space-xs) var(--space-sm); background: var(--c-paper-2); border-left: var(--rule-bar) solid var(--c-rule-2); line-height: 1.6; }

.checklist { margin-top: var(--space-2xl); }
.checklist h2 { font-size: var(--text-lg); }
.checklist ol { margin: var(--space-sm) 0 0; padding-left: 1.5em; }
.checklist li { line-height: 1.6; }
.checklist li + li { margin-top: var(--space-2xs); }

.foot { margin-top: var(--space-xl); padding-top: var(--space-xs); border-top: var(--rule-hair) solid var(--c-rule); color: var(--c-muted); font-size: var(--text-xs); max-width: 80ch; }

@media (max-width: 40rem) {
  .page-head .notice { font-size: var(--text-sm); }
  .intro > p:first-child { font-size: var(--text-base); }
  .lessons { gap: var(--space-md); }
  .stage { margin-top: var(--space-xl); }
  .checklist { padding: var(--space-md); }
}
@media (pointer: coarse) {
  .seen-btn { min-height: 44px; }
  .goto-link { min-height: 44px; }
  .check summary { padding: 13px 0; }
}
</style>
