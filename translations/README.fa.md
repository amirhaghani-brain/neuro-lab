<p align="center">
  <img src="https://raw.githubusercontent.com/amirhaghani-brain/neuro-lab/main/assets/wordmark.png" alt="NeuroLab" width="600">
</p>

<p align="center">
  <a href="https://github.com/amirhaghani-brain/neuro-lab/blob/main/README.md">English</a> ·
  <a href="https://github.com/amirhaghani-brain/neuro-lab/blob/main/translations/README.fr.md">Français</a> ·
  <a href="https://github.com/amirhaghani-brain/neuro-lab/blob/main/translations/README.de.md">Deutsch</a> ·
  <b>فارسی</b> ·
  <a href="https://github.com/amirhaghani-brain/neuro-lab/blob/main/translations/README.ar.md">العربية</a> ·
  <a href="https://github.com/amirhaghani-brain/neuro-lab/blob/main/translations/README.zh-CN.md">简体中文</a>
</p>

<p align="center" dir="rtl">
  <b>با ساختن نورون‌ها یاد بگیرید که چطور محاسبه می‌کنند. بعد نورون‌های خودتان را اندازه بگیرید، مدل کنید و به هم وصل کنید.</b><br>
  یک پنجره روی کامپیوتر خودتان، با ۳۰ ابزار پشت آن. رایگان، متن‌باز و بدون نیاز به اینترنت.
</p>

<p align="center">
  <a href="https://pypi.org/project/neurolab-cli/"><img src="https://img.shields.io/pypi/v/neurolab-cli?color=14b8a6" alt="PyPI"></a>
  <a href="https://pypi.org/project/neurolab-cli/"><img src="https://img.shields.io/pypi/pyversions/neurolab-cli" alt="Python"></a>
  <a href="https://github.com/amirhaghani-brain/neuro-lab/actions/workflows/ci.yml"><img src="https://github.com/amirhaghani-brain/neuro-lab/actions/workflows/ci.yml/badge.svg" alt="CI"></a>
  <a href="https://github.com/amirhaghani-brain/neuro-lab/blob/main/LICENSE"><img src="https://img.shields.io/badge/license-MIT-8b5cf6" alt="MIT"></a>
  <a href="https://hub.xerj.org/contributors/amirhaghani-brain"><img src="https://hub.xerj.org/contributors/amirhaghani-brain/badge.svg" alt="XERJ Corpus Hub contributor"></a>
</p>

<p align="center">
  <img src="https://raw.githubusercontent.com/amirhaghani-brain/neuro-lab/main/assets/station.jpg" alt="ایستگاه: هفده خط متن در سمت چپ، صد نورونی که این متن توصیف می‌کند و هماهنگ شلیک می‌کنند در سمت راست، و معادلهٔ یکی از آن‌ها در پایین" width="900">
</p>

<div dir="rtl">

> این متن ترجمهٔ [README انگلیسی](https://github.com/amirhaghani-brain/neuro-lab/blob/main/README.md) برای نسخهٔ <code dir="ltr">0.5.0</code> است. اگر تفاوتی دیدید، متن انگلیسی درست است. خود برنامه و راهنمای آن فعلاً به زبان انگلیسی هستند.

## دریافت برنامه

**یک فایل، بدون نصب.** فایل `NeuroLab-0.5.0-x86_64.AppImage` را از [صفحهٔ انتشارها](https://github.com/amirhaghani-brain/neuro-lab/releases) دانلود کنید، به آن اجازهٔ اجرا بدهید و رویش دوبار کلیک کنید. روی هر لینوکس ۶۴ بیتی از سال ۲۰۱۹ به بعد کار می‌کند و پایتون خودش را همراه دارد.

<div dir="ltr">

```bash
chmod +x NeuroLab-*-x86_64.AppImage
```

</div>

**یا با پایتون** نسخهٔ <code dir="ltr">3.10</code> یا جدیدتر:

<div dir="ltr">

```bash
pip install https://github.com/amirhaghani-brain/neuro-lab/releases/download/v0.5.0/neurolab_cli-0.5.0-py3-none-any.whl
lab studio                  # پنجرهٔ برنامه
lab                         # همان ابزارها در ترمینال
```

</div>

در PyPI هنوز نسخهٔ قدیمی‌تر <code dir="ltr">0.1.7</code> قرار دارد که پنجره ندارد، پس `pip install neurolab-cli` به‌تنهایی این نسخه را به شما نمی‌دهد. بعد از نصب نسخهٔ <code dir="ltr">0.5.0</code>، دستور `pip install neo h5py scipy` امکان خواندن فایل‌های NWB، ABF، MATLAB و فایل‌های دیگر را اضافه می‌کند و دستور `pip install brian2 neuron nengo snntorch` شبیه‌سازهای دیگر را.

## استودیو (Studio)

### یادگیری با ساختن

یازده پروژه، از یک نورون نشتی تا مغزی که از قانون شما پیروی می‌کند. اول حدس می‌زنید، بعد خطی را که جا افتاده می‌نویسید و همان لحظه می‌بینید چه می‌کند. ریاضی و واژه‌های تخصصی درست وقتی توضیح داده می‌شوند که به آن‌ها نیاز دارید، نه زودتر.

<p align="center">
  <img src="https://raw.githubusercontent.com/amirhaghani-brain/neuro-lab/main/assets/learn.jpg" alt="فهرست پروژه‌های یادگیری، هر کدام همراه با ریاضی‌ای که آموزش می‌دهد" width="800">
</p>

### یک نورون بنویسید

زبان **Neuro** زبان کوچکی برای نوشتن نورون‌هاست. هر معادله در متن، یک معادله در سلول است: یک خط بیشتر، یک جریان دیگر به سلول می‌دهد و یک کلمهٔ بیشتر، یک همسایه.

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

ایستگاه (Station) نورون را همان‌طور که تایپ می‌کنید زنده نشان می‌دهد: سلول به‌صورت سه‌بعدی، ولتاژ آن، اسپایک‌هایش (پتانسیل‌های عمل) و تک‌تک جمله‌های معادله‌اش با مقداری که همین حالا دارند. اسکریپت‌های پایتون هم آنجا اجرا می‌شوند و کل موتور با `import neurolab as nl` در اختیارتان است.

### شبکه‌ها را به هم وصل کنید

روی بوم (canvas) می‌کشید که چه چیزی به کجا برود. هر بلوک می‌تواند داده، معادله، نورون، شبکه‌ای که یاد می‌گیرد، اسکریپت، یا بلوکی باشد که خودتان ساخته‌اید.

<p align="center">
  <img src="https://raw.githubusercontent.com/amirhaghani-brain/neuro-lab/main/assets/canvas.jpg" alt="ده شبکهٔ کوچک که هر کدام فقط یک رقم را می‌شناسد، عدد ۳ را که با دست کشیده شده می‌خوانند" width="900">
</p>

اینجا هر یک از ده شبکه یاد گرفته است یک رقم را پیدا کند. آن‌ها با هم ۹۶٫۴٪ از ۱٬۷۹۷ رقم دست‌نویس را درست تشخیص می‌دهند، رقم‌هایی که هیچ‌کدام از شبکه‌ها قبلاً ندیده بود.

### داخل یک مغز را ببینید

<p align="center">
  <img src="https://raw.githubusercontent.com/amirhaghani-brain/neuro-lab/main/assets/brain.jpg" alt="مغز زنده: ۷۶ ناحیه با فعالیتشان، پیچ‌های تنظیم مدل و موج‌های پنج لوب" width="900">
</p>

۷۶ ناحیه، ریتم‌هایشان و سیم‌کشی میان آن‌ها. مغز را بخوابانید، یک تشنج راه بیندازید و پل میان دو نیمکره را قطع کنید، یا در یک اسکریپت قانون خودتان را به آن بدهید. دستور `lab brain build` از روی سیم‌کشی اندازه‌گیری‌شدهٔ مغز بزرگسالان سالم یک مغز می‌سازد و آن را با fMRI همان افراد می‌سنجد.

**چه چیزی واقعی است:** عددها، فعالیت، سیم‌کشی و آناتومی (میانگین مغز افرادی که اسکن شده‌اند). **چه چیزی برای چشم کشیده شده است:** شاخه‌های نورون‌ها که طبق یک قاعده رشد داده می‌شوند، و نوری که در طول آن‌ها حرکت می‌کند. خود تصویر هم این را زیر عنوان «<span dir="ltr">What is real here?</span>» (اینجا چه چیزی واقعی است؟) می‌گوید.

### سیم‌کشی یک مغز کامل را باز کنید

<div dir="ltr">

```bash
lab connectome get worm               # همهٔ نورون‌های یک کرم، با شاخه‌هایشان
lab connectome run fly -d sugar-shiu=100 --watch MN9
```

</div>

کانکتوم نقشهٔ همهٔ نورون‌ها و اتصال‌های میان آن‌هاست. برنامهٔ NeuroLab کانکتوم‌های منتشرشدهٔ یک کرم و یک مگس (۱۳۸٬۶۳۹ نورون و ۱۵٫۱ میلیون اتصال) را باز می‌کند، سه‌بعدی می‌کشد و به کار می‌اندازد. به مگس شکر بدهید تا نورونی که خرطومش را برای خوردن بالا می‌آورد به همان شدتِ [مدل منتشرشده](https://doi.org/10.1038/s41586-024-07763-9) شلیک کند. چیزی تلخ اضافه کنید تا ساکت شود. نورون‌هایی را بردارید، اتصالی را تغییر دهید، جدول خودتان را باز کنید، یا کانکتوم تازه‌ای از روی یک قاعده رشد دهید.

## ابزارها

در استودیو هر ابزار زیر پرسشی قرار دارد که به آن جواب می‌دهد، و در ترمینال یک دستور است. هر کاری را که در یکی انجام دهید، در دیگری هم پیدا می‌کنید.

### یک ثبت را باز کنید و بفهمید

<div dir="ltr">

```bash
lab open cell1.abf
```

</div>

این دستور فایل‌های CSV، NumPy و MATLAB و هر قالبی را که [Neo](https://neo.readthedocs.io) می‌خواند باز می‌کند، مانند ABF، NWB، Spike2، Blackrock و Plexon. نمودار را می‌گیرید، به‌همراه یک جمله دربارهٔ شیوهٔ شلیک هر نورون و بررسی خود ثبت: بریدگی سیگنال (clipping)، رانش (drift)، تعداد کم اسپایک، یا بیش از یک نورون در یک واحد. هر جا NeuroLab مجبور شده باشد یکای اندازه‌گیری یا آستانه‌ای را حدس بزند، می‌گوید چه حدسی زده است.

### یک نورون را بر داده‌های خودتان برازش دهید

<div dir="ltr">

```bash
lab fit cell1.abf --model adex
```

</div>

آخرین ۳۰٪ ثبت کنار گذاشته می‌شود و نقش امتحان را دارد، پس امتیاز نشان می‌دهد مدل روی داده‌ای که هرگز ندیده چه‌قدر خوب است. جواب با دستوری تمام می‌شود که نورون برازش‌شدهٔ شما را شبیه‌سازی می‌کند. وقتی فقط زمان اسپایک‌ها را داشته باشید، نورون‌های زیادی می‌توانند داده را توضیح دهند، و NeuroLab این را به شما می‌گوید و پنهانش نمی‌کند.

امتیاز خوب همهٔ جواب نیست: ممکن است اسپایک‌ها درست باشند ولی یکی از مقدارها نه. برای همین `lab check last` سه نسخهٔ نویزدار از نورون برازش‌شدهٔ شما می‌سازد که مقدارهای واقعی‌شان معلوم است، و آن‌ها را دوباره برازش می‌دهد. بعد فهرست می‌کند که ثبت شما کدام مقدارها را واقعاً مشخص می‌کند، کدام‌ها تقریبی‌اند و کدام‌ها را نباید گزارش کنید. عددهایی که می‌دهد کمترین خطایی است که باید در نظر بگیرید، نه میلهٔ خطا، چون هیچ نورون واقعی‌ای دقیقاً همان مدل نیست.

<p align="center">
  <img src="https://raw.githubusercontent.com/amirhaghani-brain/neuro-lab/main/assets/report.png" alt="یک گزارش: ولتاژ ثبت‌شده و مدل برازش‌شده روی هم" width="760">
</p>

### شبیه‌سازی در یک خط

<div dir="ltr">

```bash
lab sim izhikevich chattering
lab sim adex adapting --sweep I=200:900:8        # یک منحنی کامل جریان و نرخ شلیک
lab sim hh --stimulus ramp -p I=30
lab sim network slow-waves                       # شبکه‌ای با ۲٬۵۰۰ نورون متصل
lab sim brain rest --silence "left precentral"   # مغزی با ۷۶ ناحیه
```

</div>

| مدل | چیست | بر پایهٔ |
| :--- | :--- | :--- |
| `lif` | انباشت و شلیک نشتی (leaky integrate-and-fire) | |
| `izhikevich` | دو معادله، بیشتر الگوهای شلیک قشر مغز | Izhikevich 2003 |
| `adex` | نمایی تطبیقی، با پارامترهای قابل اندازه‌گیری | Brette & Gerstner 2005 |
| `hh` | هاجکین–هاکسلی (Hodgkin-Huxley) | Hodgkin & Huxley 1952 |
| `network` | شبکهٔ متعادل از نورون‌های تحریکی و مهاری | Brunel 2000 |
| `brain` | ۷۶ ناحیه، هر کدام یک تودهٔ نورونی (neural mass) | Jansen & Rit 1995 |

دستور `lab models adex` همهٔ پارامترها، یکای آن‌ها و معنایشان را نشان می‌دهد. نورون‌های بیشتر (Morris-Lecar، FitzHugh-Nagumo، Wang-Buzsaki، تالاموسی و قشری) و شبکه‌های بیشتر (ریتم‌های گاما و بتا، تصمیم‌گیری، حافظهٔ کاری و یادگیری) به‌صورت فایل متنی همراه برنامه هستند و می‌توانید آن‌ها را کپی کنید و تغییر دهید.

### بفهمید چرا شلیک می‌کند

<div dir="ltr">

```bash
lab phase morris-lecar --explore      # یک صفحهٔ فاز برای بازی و آزمایش
lab bifurcation hh --along I=0:180    # حالت استراحت کجا و چگونه پایداری‌اش را از دست می‌دهد
lab map adex --x I=0:1000 --y b=0:200 # هزاران نورون در یک تصویر
lab sensitivity adex                  # کدام پارامترها را باید دقیق بدانید
```

</div>

### عمیق‌تر به یک ثبت نگاه کنید

<div dir="ltr">

```bash
lab data get human-neuron             # یک نورون زندهٔ انسان، از مؤسسهٔ آلن
lab analyze cell human-neuron         # مقاومت، ثابت زمانی، رئوباز، بهره
lab analyze pairs practice/links      # کدام نورون کدام را به شلیک وامی‌دارد
lab analyze rhythm eeg-rest           # ریتم‌ها، جدا از پس‌زمینه
```

</div>

### با آن بسازید: مهندسی عصبی

<div dir="ltr">

```bash
lab sort practice/tetrode             # کدام اسپایک از کدام نورون آمده است
lab decode eeg-imagine                # دست‌ها یا پاها؟ از روی پوست سر خوانده می‌شود
lab stim nerve --shape biphasic       # کدام پالس تحریک می‌کند و آیا بار آن ایمن است
lab stim loop beta                    # پالس‌هایی در لحظهٔ درست یک ریتم
```

</div>

هر امتیاز از داده‌ای به دست می‌آید که روش آن را ندیده است، و کنار آن نتیجهٔ حدس تصادفی هم نشان داده می‌شود.

### بدانید که می‌توان به آن اعتماد کرد یا نه

<div dir="ltr">

```bash
lab accuracy      # محاسبهٔ دوبارهٔ ۷۴ جواب معلوم روی کامپیوتر شما
lab check last    # آیا نتیجه با گام زمانی ریزتر و بذرهای تصادفی دیگر هم پابرجا می‌ماند؟
                  # برای برازش: ثبت شما واقعاً کدام مقدارها را مشخص می‌کند؟
```

</div>

دستور `lab accuracy` برنامهٔ NeuroLab را با مسئله‌هایی که روی کاغذ حل شده‌اند، با عددهای چاپ‌شده در مقاله‌ها، و با NEURON و NEST مقایسه می‌کند. اختلاف هر کدام را هم نشان می‌دهد: اسپایکی که هاجکین و هاکسلی در سال ۱۹۵۲ در آکسون ماهی مرکب فرستادند، اینجا با سرعت ۱۸٫۷ متر بر ثانیه حرکت می‌کند و در مقالهٔ آن‌ها با ۱۸٫۸.

نورون‌های تکی `lif`، `izhikevich` و `adex` هر بار که شبیه‌سازی‌شان می‌کنید بررسی می‌شوند. گام زمانیِ بیش از حد درشت، بی‌سروصدا اسپایک‌های غلط می‌دهد و این بررسی آن را پیدا می‌کند.

### تکرار و مقایسه کنید

<div dir="ltr">

```bash
lab results
lab repeat 3                  # آیا تا آخرین رقم یکی است؟
lab repeat 3 -p I=350         # فقط یک چیز عوض شده است
lab compare 1 2               # دو اجرا، یا یک اجرا و یک ثبت
lab export last model.rs      # همان نورون در یک زبان یا شبیه‌ساز دیگر
lab import cell.nml           # مدلی از یک برنامهٔ دیگر، به‌صورت کدی که می‌توانید تغییر دهید
```

</div>

دستور `lab export` نورون را به زبان Rust یا برای NEURON، NEST و Brian 2 می‌نویسد، و `lab import` مدل‌های NeuroML و XPPAUT را می‌خواند. هر اجرا تنظیمات، داده‌ها و دستوری را که آن را ساخته در یک پوشهٔ ساده زیر <code dir="ltr">results/</code> نگه می‌دارد.

این کار با شبیه‌سازهای مختلف هم جواب می‌دهد. دو خط به یک اسکریپت Brian 2، NEURON، Nengo، snnTorch یا Neo اضافه کنید تا نتیجه‌اش به همان فهرست بپیوندد:

<div dir="ltr">

```python
import neurolab
neurolab.save(spike_monitor, voltage_monitor, title="My network")
```

</div>

### گسترشش دهید و ساخته‌هایتان را به اشتراک بگذارید

<div dir="ltr">

```bash
lab new tool irregular        # ابزار خودتان: یک تابع پایتون که از همان اول کار می‌کند
lab tool irregular last       # مثل بقیهٔ ابزارها فرم، نمودار و گزارش دارد
lab new reader our-amplifier  # باز کردن نوعی فایل که برنامه نمی‌شناسد
lab pack make my-lab          # مدل‌ها، ابزارها، بلوک‌ها، بوم‌ها و کانکتوم‌ها در یک فایل
lab pack look my-lab.neuropack
```

</div>

کد پایتونی که از شخص دیگری آمده باشد، هرگز اجرا نمی‌شود مگر اینکه بگویید به آن اعتماد دارید.

## در ترمینال

دستور `lab` داشبوردی باز می‌کند با همان ابزارها، یک نورون زنده که می‌توانید پیچ‌های تنظیمش را بچرخانید، و اجراهای شما. کلید `o` از همان‌جا استودیو را باز می‌کند و کلید <code dir="ltr">?</code> همهٔ کلیدها را فهرست می‌کند.

<p align="center">
  <img src="https://raw.githubusercontent.com/amirhaghani-brain/neuro-lab/main/assets/dashboard.png" alt="داشبورد در ترمینال: مغزی در حال چرخش در سمت چپ، کارهایی که می‌توانید بکنید و آخرین اجراهایتان در سمت راست" width="800">
</p>

<div dir="ltr">

```bash
lab example                        # ساختن یک ثبت برای امتحان کردن
lab open data/example-cell.csv     # چه چیزی در آن است و آیا تمیز است؟
lab fit data/example-cell.csv      # پیدا کردن نورون مدلی که مثل آن رفتار می‌کند
lab show last --report             # گزارش تعاملی در مرورگر شما
lab docs                           # راهنما: درس‌ها، روش‌ها و همهٔ دستورها
```

</div>

## اسکریپت‌ها و چارچوب‌های شما

<div dir="ltr">

```bash
lab new brian2 cortex.py      # شروع از یک نمونهٔ آماده که کار می‌کند
lab run models/cortex.py      # اجرا؛ اگر چیزی کم باشد می‌گوید چه نصب کنید
lab doctor                    # چه چیزهایی نصب است و آیا بالا می‌آیند؟
```

</div>

| کلید | چارچوب | پوشه | نمونه |
| :-: | :--- | :--- | :--- |
| `1` | JupyterLab | <code dir="ltr">notebooks/</code> | یک نورون از صفر، که با جواب دقیق سنجیده می‌شود |
| `2` | Brian 2 | <code dir="ltr">models/</code> | شبکهٔ متعادلی با ۱٬۰۰۰ نورون |
| `3` | NEURON | <code dir="ltr">models/</code> | یک جسم سلولی با یک دندریت |
| `4` | Nengo | <code dir="ltr">models/</code> | یک گروه نورون دو عدد را نگه می‌دارد و گروه بعدی آن‌ها را به توان دو می‌رساند |
| `5` | snnTorch | <code dir="ltr">models/</code> | یک دسته‌بند اسپایکی که یاد می‌گیرد |
| `6` | Neo و Elephant | <code dir="ltr">analysis/</code> | آمار قطارهای اسپایک در چندین تکرار آزمایش |

## با دستیار هوش مصنوعی

دستور `lab mcp` به دستیاری که [Model Context Protocol](https://modelcontextprotocol.io) را می‌فهمد اجازه می‌دهد از همین موتور استفاده کند، تا به‌جای حدس زدن اندازه بگیرد و شبیه‌سازی کند. برای Claude Code:

<div dir="ltr">

```bash
claude mcp add neurolab -- lab -w /path/to/your/project mcp
```

</div>

هر جواب دستوری را که آن را تکرار می‌کند نام می‌برد تا خودتان بتوانید بررسی‌اش کنید.

## حریم خصوصی

برنامهٔ NeuroLab نه حساب کاربری دارد و نه داده‌ای از استفادهٔ شما جمع می‌کند، و چیزی به هیچ جا نمی‌فرستد. فقط وقتی از شبکه استفاده می‌کند که با `lab data get` یا `lab brain build` دادهٔ باز بخواهید. هر گزارش یک فایل تکی است که بدون اینترنت باز می‌شود.

<details>
<summary><b>همهٔ دستورها</b></summary>

<br>

| دستور | چه می‌کند |
| :--- | :--- |
| `lab studio` · `lab` | پنجرهٔ برنامه؛ داشبورد در ترمینال |
| `lab flow` | اجرای یک بوم بدون پنجره |
| `lab desktop` | افزودن NeuroLab به منوی برنامه‌ها |
| `lab sim` · `lab models` | شبیه‌سازی؛ فهرست مدل‌ها، پیش‌تنظیم‌ها و پارامترها |
| `lab open` · `lab fit` · `lab example` | ثبت‌ها: دیدن، برازش یک نورون، ساختن یک ثبت برای امتحان |
| `lab analyze` | نگاه عمیق‌تر: `cell`، `trains`، `pairs`، `rhythm`، `trigger`، `crowd` |
| `lab check` · `lab accuracy` | آزمودن یک اجرا، یک ثبت، یا خود NeuroLab |
| `lab phase` · `bifurcation` · `map` · `sensitivity` | فهمیدن یک مدل |
| `lab sort` · `lab decode` · `lab stim` | مهندسی عصبی |
| `lab data` | اندازه‌گیری‌های باز و ثبت‌های تمرینی |
| `lab results` · `show` · `repeat` · `compare` · `export` | اجراهای ذخیره‌شده |
| `lab brain` | مغز سه‌بعدی و کارگاه: `build`، `tune`، `learn`، `zoom`، `lesion` |
| `lab new` · `run` · `list` · `find` · `editor` | اسکریپت‌ها و نوت‌بوک‌ها |
| `lab tool` · `lab pack` | ابزارهای خودتان، و یک فایل برای به اشتراک گذاشتن آن‌ها |
| `lab projects` · `lab doctor` | عوض کردن پروژه؛ دیدن آنچه نصب است |
| `lab docs` | درس‌ها، راهنماها و مرجع |
| `lab shell` | خط فرمان کلاسیک |
| `lab mcp` | برای دستیارهای هوش مصنوعی |

نام بلند `lab` همان `neurolab` است. دستورها روی پروژه‌ای کار می‌کنند که در آن هستید؛ گزینهٔ <code dir="ltr">-w &lt;folder&gt;</code> پروژهٔ دیگری را انتخاب می‌کند. بیشترشان <code dir="ltr">--json</code> را هم برای استفاده در اسکریپت‌ها می‌پذیرند.

</details>

<details>
<summary><b>توسعه و انتشار</b></summary>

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

آزمون‌ها موتور را با جواب‌های دقیق و، اگر نصب باشند، با Brian 2 و Neo مقایسه می‌کنند. بدون هیچ چارچوبی هم با موفقیت اجرا می‌شوند.

دستور `python tools/appimage/build.py` فایل AppImage را می‌سازد. هر چیزی که دانلود می‌کند نام برده شده و با چک‌سام آن بررسی می‌شود.

شمارهٔ نسخه در `src/neurolab/__init__.py` است. آن را تغییر دهید، یک مورد به `CHANGELOG.md` اضافه کنید و یک تگ مانند `v0.5.0` را push کنید. گردش‌کار انتشار بسته را می‌سازد، نسخه را در GitHub منتشر می‌کند و بدون رمزِ ذخیره‌شده روی PyPI قرار می‌دهد.

</details>

## مجوز

مجوز MIT؛ فایل [LICENSE](https://github.com/amirhaghani-brain/neuro-lab/blob/main/LICENSE) را ببینید. آناتومی مغز شرایط و پدیدآورندگان خودش را دارد: [SOURCES.md](https://github.com/amirhaghani-brain/neuro-lab/blob/main/src/neurolab/data/SOURCES.md).

</div>
