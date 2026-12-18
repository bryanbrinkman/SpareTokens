(function () {
  "use strict";
  var node = document.getElementById("project-progress");
  if (node && ST.boot.dashboard) ST.projectProgress(node, ST.boot.dashboard);
})();
