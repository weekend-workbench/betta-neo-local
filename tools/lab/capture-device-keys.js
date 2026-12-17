/*
 * One-shot capture of Thing/Tuya DeviceBean identity+keys from already-loaded instances.
 * Reads live beans via Java.choose (no UI navigation, avoids the detail-page crash).
 * Writes JSON to the app's own cache dir; prints only a status line (no key values) over
 * the Frida channel. The caller pulls the file to /captures and removes the guest copy.
 */
Java.perform(function () {
  var TARGET = 'com.thingclips.smart.sdk.bean.DeviceBean';
  var out = [];
  var S = function (v) { try { return v === null ? null : '' + v; } catch (e) { return null; } };
  var call = function (inst, m) { try { return S(inst[m]()); } catch (e) { return null; } };

  var collect = function (inst) {
    out.push({
      devId:     call(inst, 'getDevId'),
      uuid:      call(inst, 'getUuid'),
      localKey:  call(inst, 'getLocalKey'),
      secKey:    call(inst, 'getSecKey'),
      productId: call(inst, 'getProductId'),
      name:      call(inst, 'getName')
    });
  };

  var chooseWith = function (factory) {
    factory.choose(TARGET, { onMatch: function (i) { try { collect(i); } catch (e) {} }, onComplete: function () {} });
  };

  try { chooseWith(Java); } catch (e) { console.log('CAPTURE_DEFAULT_LOADER_ERR ' + e); }

  if (out.length === 0) {
    // Fall back to any classloader that can load the bean (plugin/split loaders).
    Java.enumerateClassLoaders({
      onMatch: function (loader) {
        try {
          var f = Java.ClassFactory.get(loader);
          f.use(TARGET);           // throws if this loader can't see it
          chooseWith(f);
        } catch (e) {}
      },
      onComplete: function () {}
    });
  }

  console.log('CAPTURE_COUNT ' + out.length);
  var path = null;
  try {
    var ctx = Java.use('android.app.ActivityThread').currentApplication().getApplicationContext();
    path = ctx.getCacheDir().getAbsolutePath() + '/dk.json';
    var json = JSON.stringify(out);
    var bytes = Java.use('java.lang.String').$new(json).getBytes();
    var fos = Java.use('java.io.FileOutputStream').$new(path);
    fos.write.overload('[B').call(fos, bytes);
    fos.close();
    console.log('CAPTURE_WROTE count=' + out.length + ' path=' + path);
  } catch (e) {
    console.log('CAPTURE_WRITE_ERR ' + e + ' count=' + out.length);
  }
});
