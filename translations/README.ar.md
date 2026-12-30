<p align="center">
  <img src="https://raw.githubusercontent.com/amirhaghani-brain/neuro-lab/main/assets/wordmark.png" alt="NeuroLab" width="600">
</p>

<p align="center">
  <a href="https://github.com/amirhaghani-brain/neuro-lab/blob/main/README.md">English</a> ·
  <a href="https://github.com/amirhaghani-brain/neuro-lab/blob/main/translations/README.fr.md">Français</a> ·
  <a href="https://github.com/amirhaghani-brain/neuro-lab/blob/main/translations/README.de.md">Deutsch</a> ·
  <a href="https://github.com/amirhaghani-brain/neuro-lab/blob/main/translations/README.fa.md">فارسی</a> ·
  <b>العربية</b> ·
  <a href="https://github.com/amirhaghani-brain/neuro-lab/blob/main/translations/README.zh-CN.md">简体中文</a>
</p>

<p align="center" dir="rtl">
  <b>تعلّم كيف تحسب العصبونات من خلال بنائها. ثم قِس عصبوناتك أنت، وابنِ نماذجها، وصِل بعضها ببعض.</b><br>
  نافذة واحدة على حاسوبك، وخلفها 30 أداة. مجاني، ومفتوح المصدر، ويعمل دون إنترنت.
</p>

<p align="center">
  <a href="https://pypi.org/project/neurolab-cli/"><img src="https://img.shields.io/pypi/v/neurolab-cli?color=14b8a6" alt="PyPI"></a>
  <a href="https://pypi.org/project/neurolab-cli/"><img src="https://img.shields.io/pypi/pyversions/neurolab-cli" alt="Python"></a>
  <a href="https://github.com/amirhaghani-brain/neuro-lab/actions/workflows/ci.yml"><img src="https://github.com/amirhaghani-brain/neuro-lab/actions/workflows/ci.yml/badge.svg" alt="CI"></a>
  <a href="https://github.com/amirhaghani-brain/neuro-lab/blob/main/LICENSE"><img src="https://img.shields.io/badge/license-MIT-8b5cf6" alt="MIT"></a>
  <a href="https://hub.xerj.org/contributors/amirhaghani-brain"><img src="https://hub.xerj.org/contributors/amirhaghani-brain/badge.svg" alt="XERJ Corpus Hub contributor"></a>
</p>

<p align="center">
  <img src="https://raw.githubusercontent.com/amirhaghani-brain/neuro-lab/main/assets/station.jpg" alt="المحطة: سبعة عشر سطرًا من النص على اليسار، والعصبونات المئة التي تصفها وهي تطلق بإيقاع واحد على اليمين، ومعادلة أحدها في الأسفل" width="900">
</p>

<div dir="rtl">

> هذه ترجمة [ملف README الإنجليزي](https://github.com/amirhaghani-brain/neuro-lab/blob/main/README.md) للإصدار <code dir="ltr">0.5.0</code>. إذا وجدت اختلافًا فالنص الإنجليزي هو الصحيح. التطبيق نفسه ودليله متاحان بالإنجليزية فقط حاليًا.

## احصل عليه

**ملف واحد، دون تثبيت أي شيء.** نزّل `NeuroLab-0.5.0-x86_64.AppImage` من [صفحة الإصدارات](https://github.com/amirhaghani-brain/neuro-lab/releases)، واسمح بتشغيله، ثم انقر عليه نقرًا مزدوجًا. يعمل على أي نظام لينكس 64 بت منذ عام 2019، ويحمل معه نسخته الخاصة من بايثون.

<div dir="ltr">

```bash
chmod +x NeuroLab-*-x86_64.AppImage
```

</div>

**أو باستخدام بايثون** <code dir="ltr">3.10</code> أو أحدث:

<div dir="ltr">

```bash
pip install https://github.com/amirhaghani-brain/neuro-lab/releases/download/v0.5.0/neurolab_cli-0.5.0-py3-none-any.whl
lab studio                  # نافذة التطبيق
lab                         # الأدوات نفسها في الطرفية
```

</div>

ما زال موقع PyPI يقدّم الإصدار الأقدم <code dir="ltr">0.1.7</code> الذي لا يحتوي على النافذة، لذا فإن `pip install neurolab-cli` وحده لا يعطيك هذا الإصدار. بعد تثبيت <code dir="ltr">0.5.0</code>، يضيف الأمر `pip install neo h5py scipy` قراءة ملفات NWB و ABF و MATLAB وغيرها، ويضيف الأمر `pip install brian2 neuron nengo snntorch` محاكيات أخرى.

## الاستوديو (Studio)

### تعلّم بالبناء

أحد عشر مشروعًا، من عصبون واحد مُسرِّب إلى دماغ يتبع قاعدتك. تخمّن أولًا، ثم تكتب السطر الناقص، وترى فورًا ما الذي يفعله. تُشرح الرياضيات والمصطلحات في اللحظة التي تحتاج إليها، لا قبل ذلك.

<p align="center">
  <img src="https://raw.githubusercontent.com/amirhaghani-brain/neuro-lab/main/assets/learn.jpg" alt="قائمة مشاريع التعلّم، ومع كل منها الرياضيات التي يعلّمها" width="800">
</p>

### اكتب عصبونًا

لغة **Neuro** لغة صغيرة لكتابة العصبونات. كل معادلة في النص هي معادلة في الخلية: سطر إضافي يمنحها تيارًا إضافيًا، وكلمة إضافية تمنحها جارًا.

<div dir="ltr">

```
neuron leaky
  v' = (rest - v + I) / tau
  rest = -65 mV, tau = 20 ms
  fire when v > -50, then v = -60, pause 2 ms

cell leaky A
push A with 20
```

</div>

تعرض المحطة (Station) العصبون حيًّا أثناء كتابتك: الخلية بالأبعاد الثلاثة، وجهدها، وجهود الفعل التي تطلقها (spikes)، وكل حدّ من حدود معادلتها بقيمته في هذه اللحظة. وتعمل نصوص بايثون البرمجية هناك أيضًا، ومعها المحرّك كاملًا عبر `import neurolab as nl`.

### صِل الشبكات بعضها ببعض

على لوحة الرسم (canvas) ترسم ما الذي يذهب إلى أين. يمكن أن تكون الكتلة بيانات، أو معادلة، أو عصبونًا، أو شبكة تتعلّم، أو نصًا برمجيًا، أو كتلة صنعتها بنفسك.

<p align="center">
  <img src="https://raw.githubusercontent.com/amirhaghani-brain/neuro-lab/main/assets/canvas.jpg" alt="عشر شبكات صغيرة، تعرف كل منها رقمًا واحدًا، تقرأ الرقم 3 المرسوم باليد" width="900">
</p>

هنا تعلّمت كل شبكة من عشر شبكات أن تجد رقمًا واحدًا. ومعًا تتعرّف على 96.4% من 1,797 رقمًا مكتوبًا بخط اليد لم يسبق لأي منها أن رآها.

### انظر داخل دماغ

<p align="center">
  <img src="https://raw.githubusercontent.com/amirhaghani-brain/neuro-lab/main/assets/brain.jpg" alt="الدماغ الحي: 76 منطقة مع نشاطها، ومقابض ضبط النموذج، وموجات خمسة فصوص" width="900">
</p>

هنا 76 منطقة، بإيقاعاتها والتوصيلات بينها. اجعل الدماغ ينام، أو أطلق نوبة صرع واقطع الجسر بين نصفيه، أو أعطه قاعدة من عندك في نص برمجي. يبني الأمر `lab brain build` دماغًا من التوصيلات المقيسة لدى بالغين أصحّاء، ويقيّمه بمقارنته بصور الرنين المغناطيسي الوظيفي (fMRI) الخاصة بهم.

**ما هو حقيقي:** الأرقام، والنشاط، والتوصيلات، والتشريح (متوسط أشخاص جرى تصويرهم). **ما هو مرسوم للعين:** فروع العصبونات التي تنمو وفق قاعدة، والضوء الذي يسري على امتدادها. والصورة نفسها تقول ذلك تحت عنوان «<span dir="ltr">What is real here?</span>» (ما الحقيقي هنا؟).

### افتح توصيلات دماغ كامل

<div dir="ltr">

```bash
lab connectome get worm               # كل عصبونات دودة، مع فروعها
lab connectome run fly -d sugar-shiu=100 --watch MN9
```

</div>

الكونيكتوم (connectome) خريطة لكل العصبونات وللوصلات بينها. يفتح NeuroLab ما نُشر منها لدودة ولذبابة (138,639 عصبونًا و 15.1 مليون وصلة)، ويرسمها بالأبعاد الثلاثة ويشغّلها. أعطِ الذبابة سكرًا، فيطلق العصبون الذي يرفع خرطومها لتأكل بالقوة نفسها التي في [النموذج المنشور](https://doi.org/10.1038/s41586-024-07763-9). أضف شيئًا مرًّا، فيصمت. احذف عصبونات، أو غيّر وصلة، أو افتح جدولًا من عندك، أو أنشئ كونيكتومًا جديدًا ينمو من قاعدة.

## الأدوات

في الاستوديو تجد كل أداة تحت السؤال الذي تجيب عنه، وفي الطرفية هي أمر. وما تفعله في أحدهما تجده في الآخر.

### افتح تسجيلًا وافهمه

<div dir="ltr">

```bash
lab open cell1.abf
```

</div>

يفتح هذا الأمر ملفات CSV و NumPy و MATLAB، وكل صيغة تقرؤها مكتبة [Neo](https://neo.readthedocs.io)، مثل ABF و NWB و Spike2 و Blackrock و Plexon. تحصل على الرسم البياني، وجملة عن طريقة إطلاق كل عصبون، وفحص للتسجيل نفسه: اقتطاع الإشارة (clipping)، أو الانجراف (drift)، أو قلة جهود الفعل، أو وجود أكثر من عصبون في الوحدة الواحدة. وإذا اضطر NeuroLab إلى تخمين وحدة قياس أو عتبة، فإنه يخبرك بما خمّنه.

### لائم عصبونًا مع بياناتك

<div dir="ltr">

```bash
lab fit cell1.abf --model adex
```

</div>

تُحجب آخر 30% من التسجيل وتُستخدم كامتحان، فتخبرك الدرجة بأداء النموذج على بيانات لم يرها من قبل. وتنتهي الإجابة بالأمر الذي يحاكي العصبون الملائَم. إذا لم يكن لديك سوى أزمنة جهود الفعل، فقد تفسّر عصبونات كثيرة البيانات نفسها، و NeuroLab يخبرك بذلك بدلًا من إخفائه.

الدرجة الجيدة ليست الإجابة كلها: قد تكون جهود الفعل صحيحة بينما إحدى القيم ليست كذلك. لذلك ينشئ الأمر `lab check last` ثلاث نسخ مشوّشة من العصبون الملائَم، قيمها الحقيقية معروفة، ثم يلائمها من جديد. بعد ذلك يسرد القيم التي يحدّدها تسجيلك فعلًا، والقيم التقريبية، والقيم التي لا ينبغي أن تنشرها. والأرقام التي يعطيها هي أقل خطأ يجب أن تحسب حسابه، وليست أشرطة خطأ، لأنه لا يوجد عصبون حقيقي يطابق النموذج تمامًا.

<p align="center">
  <img src="https://raw.githubusercontent.com/amirhaghani-brain/neuro-lab/main/assets/report.png" alt="تقرير: الجهد المسجّل والنموذج الملائَم أحدهما فوق الآخر" width="760">
</p>

### محاكاة في سطر واحد

<div dir="ltr">

```bash
lab sim izhikevich chattering
lab sim adex adapting --sweep I=200:900:8        # منحنى كامل للتيار ومعدّل الإطلاق
lab sim hh --stimulus ramp -p I=30
lab sim network slow-waves                       # شبكة من 2,500 عصبون متصل
lab sim brain rest --silence "left precentral"   # دماغ من 76 منطقة
```

</div>

| النموذج | ما هو | المرجع |
| :--- | :--- | :--- |
| `lif` | التكامل والإطلاق مع التسريب (leaky integrate-and-fire) | |
| `izhikevich` | معادلتان تعطيان معظم أنماط إطلاق القشرة الدماغية | Izhikevich 2003 |
| `adex` | أسّي تكيّفي، بمعاملات يمكن قياسها | Brette & Gerstner 2005 |
| `hh` | هودجكين–هكسلي (Hodgkin-Huxley) | Hodgkin & Huxley 1952 |
| `network` | شبكة متوازنة من عصبونات استثارية وتثبيطية | Brunel 2000 |
| `brain` | تتألف من 76 منطقة، كل منها كتلة عصبية (neural mass) | Jansen & Rit 1995 |

يعرض الأمر `lab models adex` كل معامل ووحدته ومعناه. وتأتي مع البرنامج عصبونات أخرى (Morris-Lecar و FitzHugh-Nagumo و Wang-Buzsaki، ومهادية، وقشرية) وشبكات أخرى (إيقاعات غاما وبيتا، واتخاذ قرار، والذاكرة العاملة، والتعلّم) على شكل ملفات نصية يمكنك نسخها وتعديلها.

### افهم لماذا يطلق

<div dir="ltr">

```bash
lab phase morris-lecar --explore      # مستوى طور تجرّب فيه بنفسك
lab bifurcation hh --along I=0:180    # أين يفقد وضع الراحة استقراره، وكيف
lab map adex --x I=0:1000 --y b=0:200 # آلاف العصبونات في صورة واحدة
lab sensitivity adex                  # المعاملات التي يجب أن تعرفها بدقة
```

</div>

### تعمّق في تسجيل

<div dir="ltr">

```bash
lab data get human-neuron             # عصبون بشري حي، من معهد ألين
lab analyze cell human-neuron         # المقاومة، وثابت الزمن، وتيار العتبة الأدنى، والكسب
lab analyze pairs practice/links      # أي عصبون يدفع أي عصبون إلى الإطلاق
lab analyze rhythm eeg-rest           # الإيقاعات، مفصولة عن الخلفية
```

</div>

### ابنِ به: الهندسة العصبية

<div dir="ltr">

```bash
lab sort practice/tetrode             # أي جهد فعل جاء من أي عصبون
lab decode eeg-imagine                # اليدان أم القدمان؟ قراءة من فروة الرأس
lab stim nerve --shape biphasic       # أي نبضة تستثير العصب، وهل شحنتها آمنة
lab stim loop beta                    # نبضات في اللحظة المناسبة من الإيقاع
```

</div>

كل درجة تأتي من بيانات لم ترها الطريقة، وإلى جانبها ما تعطيه المصادفة.

### اعرف هل تثق بالنتيجة

<div dir="ltr">

```bash
lab accuracy      # إعادة حساب 74 إجابة معروفة على حاسوبك
lab check last    # هل تصمد النتيجة مع خطوة زمنية أدق وبذور عشوائية أخرى؟
                  # عند الملاءمة: ما القيم التي يحدّدها التسجيل فعلًا؟
```

</div>

يقارن الأمر `lab accuracy` برنامج NeuroLab بمسائل حُلّت على الورق، وبأرقام مطبوعة في الأبحاث، وببرنامجي NEURON و NEST. ويُظهر مقدار الفرق في كل حالة: جهد الفعل الذي أرسله هودجكين وهكسلي عبر محور عصبي لحبّار عام 1952 يسير هنا بسرعة 18.7 مترًا في الثانية، وفي بحثهما بسرعة 18.8.

تُفحص العصبونات المفردة من نوع `lif` و `izhikevich` و `adex` في كل مرة تحاكيها. فالخطوة الزمنية الخشنة أكثر من اللازم تعطي جهود فعل خاطئة دون أن تلاحظ، وهذا الفحص يكشفها.

### كرّر وقارن

<div dir="ltr">

```bash
lab results
lab repeat 3                  # هل النتيجة نفسها حتى آخر خانة؟
lab repeat 3 -p I=350         # تغيير شيء واحد فقط
lab compare 1 2               # تشغيلان، أو تشغيل وتسجيل
lab export last model.rs      # العصبون نفسه بلغة أخرى أو لمحاكٍ آخر
lab import cell.nml           # نموذج من برنامج آخر، على شكل كود يمكنك تعديله
```

</div>

يكتب الأمر `lab export` العصبون بلغة Rust، أو لمحاكيات NEURON و NEST و Brian 2، ويقرأ الأمر `lab import` نماذج NeuroML و XPPAUT. يحتفظ كل تشغيل بإعداداته وبياناته والأمر الذي أنتجه، في مجلد عادي داخل <code dir="ltr">results/</code>.

ويعمل ذلك مع محاكيات مختلفة. أضف سطرين إلى نص برمجي يستخدم Brian 2 أو NEURON أو Nengo أو snnTorch أو Neo، فتنضم نتيجته إلى القائمة نفسها:

<div dir="ltr">

```python
import neurolab
neurolab.save(spike_monitor, voltage_monitor, title="My network")
```

</div>

### وسّعه، وشارك ما صنعته

<div dir="ltr">

```bash
lab new tool irregular        # أداة من صنعك: دالة بايثون واحدة تعمل كما هي
lab tool irregular last       # لها نموذج إدخال ورسوم وتقرير مثل كل الأدوات الأخرى
lab new reader our-amplifier  # فتح نوع من الملفات لا يعرفه البرنامج
lab pack make my-lab          # النماذج والأدوات والكتل واللوحات والكونيكتومات في ملف واحد
lab pack look my-lab.neuropack
```

</div>

كود بايثون القادم من شخص آخر لا يعمل أبدًا قبل أن تقول إنك تثق به.

## في الطرفية

يفتح الأمر `lab` لوحة تحكّم فيها الأدوات نفسها، وعصبون حي تدير مقابض ضبطه، وتشغيلاتك السابقة. يفتح المفتاح `o` الاستوديو من هناك، ويعرض المفتاح <code dir="ltr">?</code> كل المفاتيح.

<p align="center">
  <img src="https://raw.githubusercontent.com/amirhaghani-brain/neuro-lab/main/assets/dashboard.png" alt="لوحة التحكّم في الطرفية: دماغ يدور على اليسار، وما يمكنك فعله وآخر تشغيلاتك على اليمين" width="800">
</p>

<div dir="ltr">

```bash
lab example                        # إنشاء تسجيل للتجربة
lab open data/example-cell.csv     # ماذا فيه، وهل هو نظيف؟
lab fit data/example-cell.csv      # إيجاد نموذج العصبون الذي يتصرف مثله
lab show last --report             # التقرير التفاعلي في متصفحك
lab docs                           # الدليل: دروس وطرق وكل الأوامر
```

</div>

## نصوصك البرمجية وأطر العمل

<div dir="ltr">

```bash
lab new brian2 cortex.py      # البدء من مثال يعمل
lab run models/cortex.py      # تشغيله؛ ويخبرك بما يجب تثبيته إن نقص شيء
lab doctor                    # ما المثبّت، وهل يعمل؟
```

</div>

| المفتاح | إطار العمل | المجلد | المثال |
| :-: | :--- | :--- | :--- |
| `1` | JupyterLab | <code dir="ltr">notebooks/</code> | عصبون من الصفر، يُتحقق منه بالحل الدقيق |
| `2` | Brian 2 | <code dir="ltr">models/</code> | شبكة متوازنة من 1,000 عصبون |
| `3` | NEURON | <code dir="ltr">models/</code> | جسم خلية مع تغصّن واحد |
| `4` | Nengo | <code dir="ltr">models/</code> | مجموعة عصبونات تحفظ عددين، والمجموعة التالية تربّعهما |
| `5` | snnTorch | <code dir="ltr">models/</code> | مصنِّف يعمل بجهود الفعل ويتعلّم |
| `6` | Neo و Elephant | <code dir="ltr">analysis/</code> | إحصاءات سلاسل جهود الفعل عبر عدة محاولات |

## مع مساعد ذكاء اصطناعي

يتيح الأمر `lab mcp` لأي مساعد يدعم [Model Context Protocol](https://modelcontextprotocol.io) أن يستخدم المحرّك نفسه، فيقيس ويحاكي بدلًا من أن يخمّن. مع Claude Code:

<div dir="ltr">

```bash
claude mcp add neurolab -- lab -w /path/to/your/project mcp
```

</div>

تذكر كل إجابة الأمر الذي يعيد إنتاجها، لتتحقق منها بنفسك.

## الخصوصية

لا يطلب NeuroLab حسابًا ولا يجمع بيانات عن استخدامك، ولا يرسل أي شيء إلى أي مكان. ولا يستخدم الشبكة إلا عندما تطلب بيانات مفتوحة عبر `lab data get` أو `lab brain build`. وكل تقرير ملف واحد يُفتح دون إنترنت.

<details>
<summary><b>كل الأوامر</b></summary>

<br>

| الأمر | ماذا يفعل |
| :--- | :--- |
| `lab studio` · `lab` | نافذة التطبيق؛ ولوحة التحكّم في الطرفية |
| `lab flow` | تشغيل لوحة رسم دون النافذة |
| `lab desktop` | إضافة NeuroLab إلى قائمة التطبيقات |
| `lab sim` · `lab models` | المحاكاة؛ وعرض النماذج والإعدادات الجاهزة والمعاملات |
| `lab open` · `lab fit` · `lab example` | التسجيلات: النظر فيها، وملاءمة عصبون، وإنشاء تسجيل للتجربة |
| `lab analyze` | نظرة أعمق: `cell` و `trains` و `pairs` و `rhythm` و `trigger` و `crowd` |
| `lab check` · `lab accuracy` | اختبار تشغيل، أو تسجيل، أو NeuroLab نفسه |
| `lab phase` · `bifurcation` · `map` · `sensitivity` | فهم نموذج |
| `lab sort` · `lab decode` · `lab stim` | الهندسة العصبية |
| `lab data` | قياسات مفتوحة، وتسجيلات للتدريب |
| `lab results` · `show` · `repeat` · `compare` · `export` | التشغيلات المحفوظة |
| `lab brain` | الدماغ ثلاثي الأبعاد، والورشة: `build` و `tune` و `learn` و `zoom` و `lesion` |
| `lab new` · `run` · `list` · `find` · `editor` | النصوص البرمجية والدفاتر |
| `lab tool` · `lab pack` | أدوات من صنعك، وملف واحد لمشاركتها |
| `lab projects` · `lab doctor` | تبديل المشروع؛ ومعرفة ما هو مثبّت |
| `lab docs` | الدروس والأدلة والمرجع |
| `lab shell` | سطر الأوامر التقليدي |
| `lab mcp` | لمساعدي الذكاء الاصطناعي |

الاسم الطويل للأمر `lab` هو `neurolab`. تعمل الأوامر على المشروع الذي أنت فيه؛ ويختار <code dir="ltr">-w &lt;folder&gt;</code> مشروعًا آخر. ويقبل معظمها <code dir="ltr">--json</code> للاستخدام في النصوص البرمجية.

</details>

<details>
<summary><b>التطوير والإصدارات</b></summary>

<br>

<div dir="ltr">

```bash
git clone https://github.com/amirhaghani-brain/neuro-lab.git
cd neuro-lab
python3 -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
pytest
```

</div>

تقارن الاختبارات المحرّك بالحلول الدقيقة، وببرنامجي Brian 2 و Neo إذا كانا مثبّتين. وهي تنجح أيضًا دون أي إطار عمل.

يبني الأمر `python tools/appimage/build.py` ملف AppImage. وكل ما ينزّله مذكور بالاسم ويُتحقق منه بمجموعه الاختباري.

رقم الإصدار موجود في `src/neurolab/__init__.py`. غيّره، وأضف مدخلًا إلى `CHANGELOG.md`، وادفع وسمًا (tag) مثل `v0.5.0`. يبني سير عمل الإصدار الحزمة، وينشئ الإصدار على GitHub، وينشره على PyPI دون كلمات مرور مخزّنة.

</details>

## الترخيص

رخصة MIT، انظر [LICENSE](https://github.com/amirhaghani-brain/neuro-lab/blob/main/LICENSE). ولتشريح الدماغ شروطه ومؤلفوه: [SOURCES.md](https://github.com/amirhaghani-brain/neuro-lab/blob/main/src/neurolab/data/SOURCES.md).

</div>
