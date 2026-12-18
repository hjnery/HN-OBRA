from hnobra.nucleo import codigos


def test_sicro_vai_e_volta():
    assert codigos.sicro_composicao("0307731") == 307731
    assert codigos.texto("SICRO", 307731) == "0307731"
    assert codigos.texto("SICRO", 4011463) == "4011463"
    for t in ("M0798", "P9821", "E9050", "A9335"):
        assert codigos.texto("SICRO", codigos.sicro_insumo(t)) == t
    improdutivo = codigos.sicro_improdutivo(codigos.sicro_insumo("E9050"))
    assert improdutivo == 49050 and codigos.texto("SICRO", improdutivo) == "E9050"
    assert codigos.eh_improdutivo("SICRO", improdutivo) and not codigos.eh_improdutivo("SICRO", 19050)


def test_sinapi_fica_como_esta_e_busca_reconhece_codigo():
    assert codigos.texto("SINAPI", 87878) == "87878"
    assert codigos.numero("SINAPI", "87878") == 87878
    assert codigos.numero("SINAPI", "chapisco") is None
    assert codigos.numero("SICRO", "m0798") == 20798
    assert codigos.numero("SICRO", "307731") == 307731
    assert codigos.numero("SICRO", "brita") is None
