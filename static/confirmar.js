// Pede confirmação antes de enviar formulários perigosos (remover, apagar...).
// O texto vem do atributo data-confirmar do formulário ou do botão clicado.
// Fica num arquivo separado porque a política de segurança da página não deixa
// rodar JavaScript escrito direto no HTML.
document.addEventListener("submit", function (evento) {
  var botao = evento.submitter;
  var texto = (botao && botao.dataset.confirmar) || evento.target.dataset.confirmar;
  if (texto && !window.confirm(texto)) {
    evento.preventDefault();
  }
});
