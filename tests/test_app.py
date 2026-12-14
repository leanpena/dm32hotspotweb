import importlib.util, os, pathlib, tempfile, unittest

ROOT=pathlib.Path(__file__).resolve().parents[1]
_IMPORT_DATA=tempfile.TemporaryDirectory()
os.environ["XDG_CONFIG_HOME"]=_IMPORT_DATA.name
spec=importlib.util.spec_from_file_location("dm32_app", ROOT/"backend"/"app.py")
app=importlib.util.module_from_spec(spec); spec.loader.exec_module(app)

class ConfigTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.old=os.environ.get("DM32_MMDVM_CONFIG"); os.environ["DM32_MMDVM_CONFIG"]=str(pathlib.Path(self.tmp.name)/"host.ini")
    def tearDown(self):
        if self.old is None: os.environ.pop("DM32_MMDVM_CONFIG",None)
        else: os.environ["DM32_MMDVM_CONFIG"]=self.old
        self.tmp.cleanup()
    def valid(self):
        c=app.read_config(); c["General"].update(Callsign="LU1ABC",Id="7220001"); c["Modem"].update(RXFrequency="438800000",TXFrequency="438800000",UARTPort="/dev/ttyUSB0"); return c
    def test_frequency_must_be_simplex(self):
        c=self.valid(); c["Modem"]["TXFrequency"]="439000000"
        self.assertTrue(any("simplex" in x for x in app.validate(c)))
    def test_color_code_bounds(self):
        c=self.valid(); c["DMR"]["ColorCode"]="16"
        self.assertTrue(any("Color Code" in x for x in app.validate(c)))
    def test_brandmeister_secret_not_supported_by_verified_parser(self):
        c=self.valid(); c["DMR Network"].update(Enable="1",GatewayAddress="master.example",GatewayPort="62031")
        self.assertEqual(app.validate(c),[])
        self.assertNotIn("Password",app.read_config().get("DMR Network",{}))
    def test_ini_case_is_preserved_and_backup_created(self):
        c=self.valid(); app.write_config(c); p=app.cfg_path(); first=p.read_text()
        self.assertIn("Callsign = LU1ABC",first); self.assertIn("UARTSpeed = 115200",first)
        c["General"]["Callsign"]="LU2XYZ"; app.write_config(c)
        self.assertTrue(list(p.parent.glob(p.name+".bak-*")))
    def test_secret_redaction(self):
        app.event("Password=do-not-log", "mmdvmhost")
        self.assertNotIn("do-not-log", app.EVENTS[-1]["message"])
        self.assertIn("[oculta]",app.EVENTS[-1]["message"])
    def test_cross_platform_serial_ports_accepted(self):
        for port in ("COM3", "COM12", "/dev/ttyUSB0", "/dev/cu.usbserial-0001"):
            c=self.valid(); c["Modem"]["UARTPort"]=port
            self.assertEqual(app.validate(c),[], f"Failed for {port}")
    def test_multiprotocol_sections_written(self):
        c=self.valid()
        c["M17"]["Enable"]="1"; c["System Fusion"]["Enable"]="1"; c["D-Star"]["Enable"]="1"
        app.write_config(c)
        saved=app.read_config()
        self.assertEqual(saved["M17"]["Enable"],"1")
        self.assertEqual(saved["System Fusion"]["Enable"],"1")
        self.assertEqual(saved["D-Star"]["Enable"],"1")
    def test_event_metadata_parsing(self):
        app.event("DMR Slot 2, received RF voice header from LU1ABC to TG 722", "mmdvmhost")
        ev=app.EVENTS[-1]
        self.assertEqual(ev["protocol"],"DMR")
        self.assertIn("TS2",ev["detail"])
    def test_event_ids_stay_monotonic_across_clear(self):
        before=app.EVENT_SEQ
        app.event("antes")
        first=app.EVENTS[-1]["seq"]
        with app.STATE_LOCK:
            app.EVENTS.clear()
        app.event("después")
        second=app.EVENTS[-1]["seq"]
        self.assertEqual(first,before+1)
        self.assertGreater(second,first)
    def test_profile_name_is_url_decoded(self):
        self.assertEqual(app.profile_name("Mi%20Perfil",decode=True),"Mi Perfil")
        self.assertEqual(app.profile_name("Mi Perfil"),"Mi Perfil")
    def test_invalid_ini_does_not_break_status_or_diagnostics(self):
        app.cfg_path().write_text("[General]\nCallsign = X\n[General]\nId = 1\n",encoding="utf-8")
        status=app.get_status()
        self.assertEqual(status["radio"]["port"],"")
        checks={x["name"]:x for x in app.diagnostics()}
        self.assertFalse(checks["Configuración INI"]["ok"])
        self.assertIn("inválido",checks["Configuración INI"]["detail"].lower())
    def test_unknown_sections_and_keys_are_preserved(self):
        p=app.cfg_path(); p.parent.mkdir(parents=True,exist_ok=True)
        p.write_text("[General]\nCallsign = OLD\nExtraKey = keep-me\n\n[MQTT]\nEnable = 1\nPassword = s3cret\n",encoding="utf-8")
        c=self.valid(); app.write_config(c)
        saved=p.read_text()
        self.assertIn("Callsign = LU1ABC",saved)
        self.assertIn("ExtraKey = keep-me",saved)
        self.assertIn("[MQTT]",saved)
        self.assertIn("Password = s3cret",saved)
    def test_invalid_existing_ini_can_be_replaced(self):
        c=self.valid()
        p=app.cfg_path(); p.parent.mkdir(parents=True,exist_ok=True)
        p.write_text("[General]\nCallsign = X\n[General]\nId = 1\n",encoding="utf-8")
        app.write_config(c)
        saved=app.read_config()
        self.assertEqual(saved["General"]["Callsign"],"LU1ABC")
        self.assertEqual(saved["General"]["Id"],"7220001")
    def test_render_ini_does_not_invent_password(self):
        c=self.valid(); c["DMR Network"].update(Enable="1",GatewayAddress="master.example")
        self.assertNotIn("Password",app.render_ini(c))
    def test_dm32uv_hotspot_defaults_to_slot2_only(self):
        c=app.read_config()
        self.assertEqual(c["DMR Network"]["Slot1"],"0")
        self.assertEqual(c["DMR Network"]["Slot2"],"1")
    def test_satellite_bands_are_rejected(self):
        for hz in ("145800000","146000000","435000000","438000000"):
            c=self.valid(); c["Modem"]["RXFrequency"]=hz; c["Modem"]["TXFrequency"]=hz
            self.assertTrue(any("satélites" in x for x in app.validate(c)),hz)
        for hz in ("145799999","146001000","434999999","438005000"):
            c=self.valid(); c["Modem"]["RXFrequency"]=hz; c["Modem"]["TXFrequency"]=hz
            self.assertEqual(app.validate(c),[],hz)
    def test_uhf_presets_are_accepted(self):
        presets=("430100000","430500000","431000000","432000000","433100000",
                 "433900000","434100000","434500000","438100000","438800000")
        for hz in presets:
            c=self.valid(); c["Modem"]["RXFrequency"]=hz; c["Modem"]["TXFrequency"]=hz
            self.assertEqual(app.validate(c),[],hz)

if __name__=="__main__": unittest.main()
