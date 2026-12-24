const vscode = require("vscode");

function activate(context) {
  context.subscriptions.push(
    vscode.commands.registerCommand("transparentCodeOss.openSettings", () => {
      vscode.commands.executeCommand("workbench.action.openSettings", "transparentCodeOss");
    })
  );
}

function deactivate() {}

module.exports = { activate, deactivate };
