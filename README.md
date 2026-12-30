<div align="center">
<img src="preview/icon.png" width="92" alt="NetSpeedWidget">

# NetSpeedWidget

Live network traffic and ping on your Windows desktop, with a Persian interface.

**[دانلود برای ویندوز ۶۴ بیتی](https://github.com/imantaheri97/NetSpeedWidget/releases/latest/download/NetSpeedWidget.exe)** · [آموزش فارسی](docs/guide-fa.md) · [Release notes](https://github.com/imantaheri97/NetSpeedWidget/releases)

<img src="preview/widget.png" width="324" alt="نمای کامل با سرعت، نمودار و پینگ">
<br><br>
<img src="preview/compact.png" width="324" alt="نوار فشردهٔ سرعت">
</div>

<div dir="rtl">

## سرعت شبکه روی دسکتاپ

سرعت دانلود و آپلود را هر ثانیه ببینید. با نگه داشتن نشانگر روی نمودار می‌توانید سرعت چند ثانیه قبل را هم بخوانید. برای داشتن فضای بیشتر روی صفحه، با دکمهٔ کنار چرخ‌دنده به حالت فشرده بروید.

## شروع در سه گام

۱. [فایل اجرایی](https://github.com/imantaheri97/NetSpeedWidget/releases/latest/download/NetSpeedWidget.exe) را دانلود و اجرا کنید. نیازی به نصب پایتون نیست.

۲. ویجت را با ماوس به جای دلخواه بکشید. با راست‌کلیک می‌توانید جای آن را قفل کنید.

۳. روی چرخ‌دنده بزنید و از بخش «شبکه و پینگ» کارت شبکه را انتخاب کنید. اگر از VPN استفاده می‌کنید، انتخاب یک کارت مشخص کمک می‌کند ترافیک دوبار شمرده نشود.

## تنظیمات و پیش‌نمایش

واحد نمایش سرعت را بین بایت و بیت بر ثانیه تغییر دهید. نمودار می‌تواند ۲۰ تا ۱۸۰ ثانیهٔ اخیر را نشان دهد. برای تغییر ظاهر، از پوسته‌های تیره، روشن و شیشه‌ای شروع کنید و رنگ، اندازه و قلم را به سلیقهٔ خود تنظیم کنید.

![تنظیمات ویجت با اعداد نمونه](preview/settings.png)

اعداد بالا نمونه‌اند. ویجت ترافیک واقعی کارت شبکه را می‌خواند. برای سنجش حداکثر سرعت اینترنت دانلود آزمایشی انجام نمی‌دهد.

**پینگ** به‌صورت پیش‌فرض هر ۵ ثانیه یک درخواست به `1.1.1.1` می‌فرستد. می‌توانید مقصد را تغییر دهید یا پینگ را خاموش کنید. در حالت فشرده ارسال پینگ متوقف می‌شود.

[راهنمای تنظیمات، میان‌برها و رفع اشکال](docs/guide-fa.md) · [گزارش مشکل](https://github.com/imantaheri97/NetSpeedWidget/issues)

</div>

## Run from source

On 64-bit Windows with Python 3.11 or newer, double-click `run_net_speed_v2_2.bat` or run these commands from the repository root in PowerShell. The original filenames and settings keys are retained for compatibility with v2.2.

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements_net_speed_v2_2.txt
.\.venv\Scripts\python.exe net_speed_v2_2.py
```

## Test and build

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\python.exe -m pip install pyinstaller
.\.venv\Scripts\python.exe -m PyInstaller --onefile --windowed --noupx --name NetSpeedWidget --icon assets\NetSpeedWidget.ico net_speed_v2_2.py
Start-Process .\dist\NetSpeedWidget.exe -ArgumentList '--check' -Wait -PassThru
```

The check renders the widget and settings using temporary preferences, without sending pings. A successful check returns exit code 0.

## License

NetSpeedWidget is released under the [MIT License](LICENSE). Third-party libraries retain their own licenses.
